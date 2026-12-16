"""Stage 6 AI generation orchestration: rate safeguard, controlled fallback, parsing & DB persistence."""

from __future__ import annotations

import json
import re
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass

from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ServiceUnavailableError
from app.core.logging import get_logger
from app.models.generation import GeneratedPost, GenerationRun
from app.models.user import User
from app.repositories.generation_repository import GenerationRepository
from app.services.activity_service import ActivityService
from app.schemas.generation import (
    GeneratePostRequest,
    GeneratedPostResponse,
    GenerationMetadataResponse,
    RegeneratePostRequest,
    UpdateGeneratedPostRequest,
)
from app.schemas.rag import RetrievalSummaryResponse, RetrievedExampleProvenance
from app.services.ai.base import (
    AIProviderBaseError,
    AIProviderConfigError,
    AIProviderError,
    AIProviderRateLimitError,
    ProviderGenerationRequest,
    ProviderGenerationResult,
    ProviderName,
)
from app.services.ai.prompt_builder import PromptBuilder
from app.services.ai.provider_factory import AIProviderFactory
from app.services.finetuning.adapter_manager import AdapterManager
from app.services.finetuning.local_inference import (
    BaseLocalLoRAGenerator,
    DefaultLocalLoRAGenerator,
)
from app.services.rag.embedding_service import BaseEmbeddingService
from app.services.rag.rag_service import RAGService
from app.services.rag.retrieval_service import RetrievalPipelineResult

logger = get_logger(__name__)

_HASHTAG_RE = re.compile(r"#([A-Za-z][A-Za-z0-9_]{1,49})")


class InMemoryGenerationRateLimiter:
    """Process-local sliding-window per-user safeguard for generation endpoints."""

    def __init__(self, max_calls_per_minute: int) -> None:
        self.max_calls_per_minute = max_calls_per_minute
        self._timestamps: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(self, user_key: str) -> None:
        """Raise AIProviderRateLimitError if caller exceeded per-minute application budget."""
        now = time.monotonic()
        cutoff = now - 60.0
        bucket = self._timestamps[user_key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_calls_per_minute:
            raise AIProviderRateLimitError(
                "application",
                detail="Generation rate limit reached. Please wait a minute before trying again.",
            )
        bucket.append(now)


@dataclass(frozen=True, slots=True)
class ParsedPostOutput:
    """Normalized LinkedIn post components extracted from AI provider text."""

    content: str
    hook: str | None
    hashtags: list[str]
    call_to_action: str | None


def sanitize_hashtags(raw_tags: list[str], *, enabled: bool) -> list[str]:
    """Normalize hashtags into unique `#Tag` strings or return empty when disabled."""
    if not enabled:
        return []
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in raw_tags:
        token = str(raw).strip().lstrip("#")
        token = re.sub(r"[^A-Za-z0-9_]", "", token)
        if len(token) < 2 or not token[0].isalpha():
            continue
        formatted = f"#{token[:49]}"
        lowered = formatted.lower()
        if lowered not in seen:
            seen.add(lowered)
            cleaned.append(formatted)
        if len(cleaned) >= 8:
            break
    return cleaned


def _extract_hashtags_from_text(text: str) -> list[str]:
    return sanitize_hashtags(_HASHTAG_RE.findall(text), enabled=True)


def parse_generated_output(
    raw_text: str,
    *,
    include_hashtags: bool,
    provider_name: str,
) -> ParsedPostOutput:
    """Parse structured JSON or clean plain-text LinkedIn copy from provider output."""
    stripped = raw_text.strip()
    if not stripped:
        raise AIProviderError(
            provider_name,
            f"AI provider '{provider_name}' returned an empty generation response.",
        )

    candidate = stripped
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", candidate, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        candidate = fence_match.group(1).strip()

    if candidate.startswith("{") and candidate.endswith("}"):
        try:
            payload = json.loads(candidate)
        except json.JSONDecodeError:
            payload = None
        if isinstance(payload, dict):
            content_raw = payload.get("content")
            if not isinstance(content_raw, str) or not content_raw.strip():
                raise AIProviderError(
                    provider_name,
                    f"AI provider '{provider_name}' returned malformed JSON without post content.",
                )
            content = content_raw.strip()
            hook_val = payload.get("hook")
            hook = hook_val.strip() if isinstance(hook_val, str) and hook_val.strip() else None
            cta_val = payload.get("call_to_action")
            cta = cta_val.strip() if isinstance(cta_val, str) and cta_val.strip() else None
            tags_val = payload.get("hashtags")
            raw_tags = (
                [str(item) for item in tags_val]
                if isinstance(tags_val, list)
                else _HASHTAG_RE.findall(content)
            )
            hashtags = sanitize_hashtags(raw_tags, enabled=include_hashtags)
            return ParsedPostOutput(
                content=content,
                hook=hook or content.splitlines()[0].strip()[:240],
                hashtags=hashtags,
                call_to_action=cta,
            )

    # Plain-text response fallback when a model does not return strict JSON
    lines = [line.strip() for line in candidate.splitlines() if line.strip()]
    hook = lines[0][:240] if lines else None
    hashtags = _extract_hashtags_from_text(candidate) if include_hashtags else []
    return ParsedPostOutput(
        content=candidate,
        hook=hook,
        hashtags=hashtags,
        call_to_action=None,
    )


def compute_content_metrics(text: str, hashtags: list[str], *, has_hook: bool, has_cta: bool) -> dict[str, int | bool]:
    """Compute structural text metrics stored on GeneratedPost."""
    words = [part for part in text.strip().split() if part]
    return {
        "word_count": len(words),
        "char_count": len(text),
        "has_hook": has_hook,
        "has_cta": has_cta or ("?" in text[-180:] if len(text) >= 1 else False),
        "hashtag_count": len(hashtags),
    }


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def to_generated_post_response(
    post: GeneratedPost,
    run: GenerationRun,
    *,
    fallback_used: bool = False,
    requested_provider: str | None = None,
) -> GeneratedPostResponse:
    active_text = post.edited_content if post.edited_content is not None else post.content
    hashtags = list(post.hashtags or [])
    words = [part for part in active_text.strip().split() if part]
    meta_raw = run.retrieval_metadata if isinstance(run.retrieval_metadata, dict) else {}
    generation_mode = str(meta_raw.get("generation_mode") or "standard")
    rag_enabled = bool(meta_raw.get("rag_enabled", False))
    retrieval_summary = (
        RetrievalSummaryResponse.model_validate(meta_raw["retrieval_summary"])
        if isinstance(meta_raw.get("retrieval_summary"), dict)
        else None
    )
    retrieved_examples = [
        RetrievedExampleProvenance.model_validate(item)
        for item in (meta_raw.get("retrieved_examples") or [])
        if isinstance(item, dict)
    ]
    adapter_id_raw = meta_raw.get("adapter_id")
    adapter_id_val = uuid.UUID(str(adapter_id_raw)) if adapter_id_raw else None
    adapter_name_val = (
        str(meta_raw["adapter_name"]) if meta_raw.get("adapter_name") else None
    )
    return GeneratedPostResponse(
        generation_id=run.id,
        post_id=post.id,
        topic=post.topic or "",
        description=post.description,
        target_audience=post.target_audience or "Business Professionals",
        tone=post.writing_tone or "professional",
        post_format=post.post_format or "standard",
        length=post.content_length or "medium",
        hook=post.hook,
        content=post.content,
        edited_content=post.edited_content,
        hashtags=hashtags,
        call_to_action=post.call_to_action,
        provider=run.provider,
        model=run.model_name,
        character_count=len(active_text),
        word_count=len(words),
        is_saved=post.is_saved,
        created_at=post.created_at,
        updated_at=post.updated_at,
        generation_metadata=GenerationMetadataResponse(
            latency_ms=run.latency_ms or 0,
            prompt_tokens=run.prompt_tokens,
            completion_tokens=run.completion_tokens,
            prompt_template_version=run.prompt_template_version,
            fallback_used=fallback_used,
            requested_provider=requested_provider,
            generation_mode=generation_mode,
            rag_enabled=rag_enabled,
            retrieval_summary=retrieval_summary,
            retrieved_examples=retrieved_examples,
            adapter_id=adapter_id_val,
            adapter_name=adapter_name_val,
        ),
    )


_to_response = to_generated_post_response


class GenerationService:
    """Orchestrates prompt engineering, provider execution, fallback, and owned post storage."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        provider_factory: AIProviderFactory | None = None,
        rate_limiter: InMemoryGenerationRateLimiter | None = None,
        embedding_service: BaseEmbeddingService | None = None,
        local_lora_generator: BaseLocalLoRAGenerator | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.repo = GenerationRepository(session)
        self.prompt_builder = PromptBuilder(settings)
        self.provider_factory = provider_factory or AIProviderFactory(settings)
        self.rate_limiter = rate_limiter
        self.embedding_service = embedding_service
        self.local_lora_generator = local_lora_generator or DefaultLocalLoRAGenerator()

    async def _invoke_with_retries(
        self,
        provider_name: ProviderName,
        request: ProviderGenerationRequest,
    ) -> ProviderGenerationResult:
        provider = self.provider_factory.get_provider(provider_name)
        provider.validate_configuration()

        max_attempts = 1 + self.settings.AI_MAX_RETRIES
        last_error: AIProviderBaseError | None = None
        for attempt in range(max_attempts):
            try:
                return await provider.generate(
                    request,
                    timeout_seconds=self.settings.AI_REQUEST_TIMEOUT_SECONDS,
                )
            except AIProviderBaseError as exc:
                last_error = exc
                if not exc.retryable or attempt + 1 >= max_attempts:
                    raise

        assert last_error is not None  # pragma: no cover - loop executes at least once
        raise last_error

    async def _execute_with_fallback(
        self,
        *,
        requested_provider: ProviderName | None,
        request: ProviderGenerationRequest,
    ) -> tuple[ProviderGenerationResult, bool]:
        primary_name: ProviderName = requested_provider or self.settings.AI_DEFAULT_PROVIDER
        try:
            result = await self._invoke_with_retries(primary_name, request)
            return result, False
        except AIProviderBaseError as primary_err:
            # Never switch providers silently if the user explicitly requested a provider.
            if requested_provider is not None or not self.settings.AI_FALLBACK_ENABLED:
                raise
            # Only fall back on retryable outage / timeout / rate-limit errors.
            if not primary_err.retryable and not isinstance(primary_err, AIProviderConfigError):
                raise

            alt_provider = self.provider_factory.get_alternative_provider(primary_name)
            if not alt_provider.is_configured():
                raise

            logger.info(
                "Primary AI provider '%s' failed (%s); falling back to '%s'",
                primary_name,
                primary_err.error_code,
                alt_provider.provider_name,
            )
            alt_result = await alt_provider.generate(
                request,
                timeout_seconds=self.settings.AI_REQUEST_TIMEOUT_SECONDS,
            )
            return alt_result, True

    async def generate_single(
        self,
        payload: GeneratePostRequest,
        current_user: User,
    ) -> GeneratedPostResponse:
        """Generate a personalized LinkedIn post and persist owned run/post records."""
        if self.rate_limiter is not None:
            self.rate_limiter.check_and_record(str(current_user.id))

        rag_outcome: RetrievalPipelineResult | None = None
        selected_adapter = None
        selected_adapter_dir = None

        if payload.generation_mode == "rag_few_shot":
            rag_outcome = await RAGService(
                self.session,
                self.settings,
                embedding_service=self.embedding_service,
            ).prepare_generation_context(payload, current_user)
        elif payload.generation_mode == "local_lora":
            selected_adapter, selected_adapter_dir = await AdapterManager(
                self.session, self.settings
            ).resolve_ready_adapter_for_generation(payload.adapter_id, current_user)

        built = self.prompt_builder.build(
            topic=payload.topic,
            description=payload.description,
            target_audience=payload.target_audience,
            tone=payload.tone,
            post_format=payload.post_format,
            length=payload.length,
            keywords=payload.keywords,
            call_to_action=payload.call_to_action,
            include_hashtags=payload.include_hashtags,
            include_emojis=payload.include_emojis,
            rag_context=rag_outcome.context_text if rag_outcome else None,
        )
        provider_request = ProviderGenerationRequest(
            system_instruction=built.system_instruction,
            user_prompt=built.user_prompt,
            temperature=(
                self.settings.LOCAL_TEMPERATURE
                if selected_adapter is not None
                else self.settings.AI_TEMPERATURE
            ),
            max_tokens=(
                min(built.max_tokens, self.settings.LOCAL_MAX_NEW_TOKENS)
                if selected_adapter is not None
                else built.max_tokens
            ),
        )

        if selected_adapter is not None and selected_adapter_dir is not None:
            provider_result = await self.local_lora_generator.generate_with_adapter(
                adapter=selected_adapter,
                adapter_dir=selected_adapter_dir,
                request=provider_request,
                settings=self.settings,
            )
            fallback_used = False
        else:
            provider_result, fallback_used = await self._execute_with_fallback(
                requested_provider=payload.provider,
                request=provider_request,
            )

        parsed = parse_generated_output(
            provider_result.raw_text,
            include_hashtags=payload.include_hashtags,
            provider_name=provider_result.provider,
        )

        cta_final = payload.call_to_action or parsed.call_to_action
        metrics = compute_content_metrics(
            parsed.content,
            parsed.hashtags,
            has_hook=bool(parsed.hook),
            has_cta=bool(cta_final),
        )

        retrieval_metadata_json = None
        if rag_outcome is not None:
            provenance_compact = [
                item.model_copy(update={"content": None}).model_dump(mode="json")
                for item in rag_outcome.examples
            ]
            retrieval_metadata_json = {
                "generation_mode": "rag_few_shot",
                "rag_enabled": True,
                "dataset_ids": [str(ds_id) for ds_id in (payload.dataset_ids or [])],
                "retrieval_top_k": payload.retrieval_top_k,
                "similarity_threshold": payload.similarity_threshold,
                "retrieval_summary": rag_outcome.summary.model_dump(mode="json"),
                "retrieved_examples": provenance_compact,
            }
        elif selected_adapter is not None:
            retrieval_metadata_json = {
                "generation_mode": "local_lora",
                "rag_enabled": False,
                "adapter_id": str(selected_adapter.id),
                "adapter_name": selected_adapter.name,
            }

        strategy_name = (
            f"rag_few_shot_{provider_result.provider}"
            if rag_outcome is not None
            else (
                f"local_lora_{selected_adapter.method}"
                if selected_adapter is not None
                else f"direct_{provider_result.provider}"
            )
        )

        run = GenerationRun(
            user_id=current_user.id,
            persona_id=None,
            strategy=strategy_name,
            provider=provider_result.provider,
            model_name=provider_result.model,
            adapter_version=str(selected_adapter.id) if selected_adapter is not None else None,
            prompt_template_version=built.prompt_version,
            final_prompt=built.rendered_prompt,
            latency_ms=provider_result.latency_ms,
            prompt_tokens=provider_result.prompt_tokens,
            completion_tokens=provider_result.completion_tokens,
            status="completed",
            retrieval_metadata=retrieval_metadata_json,
        )
        try:
            await self.repo.add_run(run)
            post = GeneratedPost(
                generation_run_id=run.id,
                user_id=current_user.id,
                topic=payload.topic,
                description=payload.description,
                target_audience=payload.target_audience,
                writing_tone=payload.tone,
                post_format=payload.post_format,
                content_length=payload.length,
                hook=parsed.hook,
                call_to_action=cta_final,
                hashtags=parsed.hashtags,
                content=parsed.content,
                word_count=int(metrics["word_count"]),
                char_count=int(metrics["char_count"]),
                has_hook=bool(metrics["has_hook"]),
                has_cta=bool(metrics["has_cta"]),
                hashtag_count=int(metrics["hashtag_count"]),
                is_saved=False,
            )
            await self.repo.add_post(post)
            await ActivityService(self.session).record(
                user_id=current_user.id,
                event_type="post_generated",
                resource_type="generated_post",
                resource_id=post.id,
                dedup_key=f"gen:{run.id}",
                metadata={
                    "topic": payload.topic,
                    "provider": provider_result.provider,
                    "generation_mode": payload.generation_mode,
                    "post_format": payload.post_format,
                },
            )
            await self.session.commit()
            await self.session.refresh(post)
            await self.session.refresh(run)
        except Exception as exc:
            await self.session.rollback()
            logger.exception("Failed persisting Stage 6 generation record: %s", exc)
            raise ServiceUnavailableError(
                "Generated content could not be persisted to the database.",
                error_code="DATABASE_SAVE_ERROR",
            ) from exc

        logger.info(
            "Stage 6 generation completed (user_id=%s, generation_id=%s, provider=%s)",
            current_user.id,
            run.id,
            run.provider,
        )
        return _to_response(
            post,
            run,
            fallback_used=fallback_used,
            requested_provider=payload.provider,
        )

    async def regenerate(
        self,
        generation_id: uuid.UUID,
        override: RegeneratePostRequest,
        current_user: User,
    ) -> GeneratedPostResponse:
        """Regenerate a LinkedIn post from an existing user-owned generation run."""
        existing_run = await self.repo.get_run_with_post(generation_id)
        if existing_run is None or existing_run.generated_post is None or existing_run.generated_post.deleted_at is not None:
            raise NotFoundError(
                "Generation run not found.", error_code="GENERATION_NOT_FOUND"
            )
        if existing_run.user_id != current_user.id:
            raise ForbiddenError(
                "You do not have permission to access this generation run.",
                error_code="POST_ACCESS_DENIED",
            )

        prev = existing_run.generated_post
        provider_choice = override.provider
        if provider_choice is None and existing_run.provider in {"groq", "gemini"}:
            provider_choice = existing_run.provider  # type: ignore[assignment]

        meta_raw = (
            existing_run.retrieval_metadata
            if isinstance(existing_run.retrieval_metadata, dict)
            else {}
        )
        was_rag = bool(meta_raw.get("rag_enabled")) or existing_run.strategy.startswith("rag_few_shot")
        was_lora = (
            str(meta_raw.get("generation_mode") or "") == "local_lora"
            or existing_run.strategy.startswith("local_lora")
        )
        saved_dataset_ids = [
            uuid.UUID(str(raw_id))
            for raw_id in (meta_raw.get("dataset_ids") or [])
            if raw_id
        ]
        saved_adapter_id = (
            uuid.UUID(str(meta_raw["adapter_id"])) if meta_raw.get("adapter_id") else None
        )
        regen_request = GeneratePostRequest(
            topic=prev.topic or "LinkedIn Post",
            description=prev.description,
            target_audience=prev.target_audience or "Business Professionals",
            tone=(prev.writing_tone or "professional"),  # type: ignore[arg-type]
            post_format=(prev.post_format or "standard"),  # type: ignore[arg-type]
            length=(prev.content_length or "medium"),  # type: ignore[arg-type]
            keywords=[],
            call_to_action=prev.call_to_action,
            provider=provider_choice,
            include_hashtags=bool(prev.hashtags),
            include_emojis=False,
            generation_mode=(
                "local_lora" if was_lora else ("rag_few_shot" if was_rag else "standard")
            ),
            dataset_ids=saved_dataset_ids or None,
            retrieval_top_k=meta_raw.get("retrieval_top_k"),
            similarity_threshold=meta_raw.get("similarity_threshold"),
            adapter_id=saved_adapter_id,
        )
        return await self.generate_single(regen_request, current_user)

    async def get_owned_post(
        self,
        post_id: uuid.UUID,
        current_user: User,
    ) -> GeneratedPostResponse:
        """Fetch an owned GeneratedPost by ID."""
        post = await self.repo.get_post_with_run(post_id)
        if post is None:
            raise NotFoundError("Generated post not found.", error_code="POST_NOT_FOUND")
        if post.user_id != current_user.id:
            raise ForbiddenError(
                "You do not have permission to access this generated post.",
                error_code="POST_ACCESS_DENIED",
            )
        return _to_response(post, post.generation_run)

    async def update_owned_post(
        self,
        post_id: uuid.UUID,
        payload: UpdateGeneratedPostRequest,
        current_user: User,
    ) -> GeneratedPostResponse:
        """Save and/or edit a generated post belonging strictly to current_user."""
        post = await self.repo.get_post_with_run(post_id)
        if post is None:
            raise NotFoundError("Generated post not found.", error_code="POST_NOT_FOUND")
        if post.user_id != current_user.id:
            raise ForbiddenError(
                "You do not have permission to modify this generated post.",
                error_code="POST_ACCESS_DENIED",
            )

        if payload.expected_updated_at is not None:
            if _as_utc(post.updated_at).replace(microsecond=0) != _as_utc(
                payload.expected_updated_at
            ).replace(microsecond=0):
                raise ConflictError(
                    "This post was modified after you opened it. Reload the latest version before saving.",
                    error_code="POST_CONFLICT",
                )

        content_or_tags_changed = False
        favorite_changed_to: bool | None = None

        if payload.edited_content is not None and payload.edited_content != post.edited_content:
            post.edited_content = payload.edited_content
            content_or_tags_changed = True
        if payload.hashtags is not None:
            post.hashtags = sanitize_hashtags(payload.hashtags, enabled=True)
            content_or_tags_changed = True
        if payload.is_saved is not None and payload.is_saved != post.is_saved:
            post.is_saved = payload.is_saved
            favorite_changed_to = payload.is_saved

        active_text = post.edited_content if post.edited_content is not None else post.content
        metrics = compute_content_metrics(
            active_text,
            list(post.hashtags or []),
            has_hook=bool(post.hook),
            has_cta=bool(post.call_to_action),
        )
        post.word_count = int(metrics["word_count"])
        post.char_count = int(metrics["char_count"])
        post.hashtag_count = int(metrics["hashtag_count"])

        activity = ActivityService(self.session)
        if content_or_tags_changed:
            await activity.record(
                user_id=current_user.id,
                event_type="post_edited",
                resource_type="generated_post",
                resource_id=post.id,
                metadata={"topic": post.topic},
            )
        if favorite_changed_to is not None:
            await activity.record(
                user_id=current_user.id,
                event_type="post_favorited" if favorite_changed_to else "post_unfavorited",
                resource_type="generated_post",
                resource_id=post.id,
                metadata={"topic": post.topic},
            )

        try:
            await self.session.commit()
            await self.session.refresh(post)
        except Exception as exc:
            await self.session.rollback()
            logger.exception("Failed updating Stage 6 generated post: %s", exc)
            raise ServiceUnavailableError(
                "Could not save changes to the database.",
                error_code="DATABASE_SAVE_ERROR",
            ) from exc

        return _to_response(post, post.generation_run)
