"""Evaluation dataset workflow: ownership checks, deduplication, provenance & Stage 7 imports."""

from __future__ import annotations

import hashlib
import random
import re
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.core.logging import get_logger
from app.models.evaluation_benchmark import EvaluationDataset, EvaluationExample
from app.models.user import User
from app.repositories.dataset_repository import DatasetRepository
from app.repositories.evaluation_repository import EvaluationDatasetRepository
from app.repositories.rag_repository import DatasetIndexRepository
from app.schemas.evaluation import (
    AddEvaluationExamplesRequest,
    CreateEvaluationDatasetRequest,
    CreateEvaluationExampleItem,
    EvaluationDatasetDeleteResponse,
    EvaluationDatasetDetailResponse,
    EvaluationDatasetResponse,
    EvaluationExampleResponse,
)

logger = get_logger(__name__)
_WHITESPACE_RE = re.compile(r"\s+")


def _hash_example_key(prompt_text: str, topic: str, reference_post: str | None) -> str:
    norm_prompt = _WHITESPACE_RE.sub(" ", prompt_text.strip().lower())
    norm_topic = _WHITESPACE_RE.sub(" ", topic.strip().lower())
    norm_ref = _WHITESPACE_RE.sub(" ", (reference_post or "").strip().lower())
    return hashlib.sha256(f"{norm_topic}||{norm_prompt}||{norm_ref}".encode("utf-8")).hexdigest()


def _to_dataset_response(ds: EvaluationDataset) -> EvaluationDatasetResponse:
    return EvaluationDatasetResponse(
        id=ds.id,
        user_id=ds.user_id,
        source_dataset_id=ds.source_dataset_id,
        name=ds.name,
        description=ds.description,
        source_type=ds.source_type,
        split_seed=ds.split_seed,
        split_ratio=ds.split_ratio,
        total_examples=ds.total_examples,
        eligible_examples=ds.eligible_examples,
        excluded_examples=ds.excluded_examples,
        duplicates_removed=ds.duplicates_removed,
        reference_count=ds.reference_count,
        has_references=ds.reference_count > 0,
        metadata=dict(ds.metadata_json or {}),
        created_at=ds.created_at,
        updated_at=ds.updated_at,
    )


def _to_example_response(ex: EvaluationExample) -> EvaluationExampleResponse:
    return EvaluationExampleResponse(
        id=ex.id,
        evaluation_dataset_id=ex.evaluation_dataset_id,
        source_dataset_id=ex.source_dataset_id,
        source_record_id=ex.source_record_id,
        source_row_number=ex.source_row_number,
        prompt_text=ex.prompt_text,
        topic=ex.topic,
        target_audience=ex.target_audience,
        writing_tone=ex.writing_tone,
        post_format=ex.post_format,
        content_length=ex.content_length,
        language=ex.language,
        keywords=list(ex.keywords or []),
        reference_post=ex.reference_post,
        has_reference=bool(ex.reference_post and ex.reference_post.strip()),
        reference_metadata=dict(ex.reference_metadata or {}),
        eligible=ex.eligible,
        exclusion_reason=ex.exclusion_reason,
        created_at=ex.created_at,
    )


def _validate_item_eligibility(item: CreateEvaluationExampleItem) -> tuple[bool, str | None]:
    if len(item.prompt_text.strip()) < 8:
        return False, "Prompt text must contain at least 8 non-whitespace characters."
    if item.reference_post is not None and len(item.reference_post.strip()) < 15:
        return (
            False,
            "Supplied reference_post must contain at least 15 characters when provided.",
        )
    return True, None


class EvaluationDatasetService:
    """Manages ownership-scoped curated and imported evaluation suites."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.repo = EvaluationDatasetRepository(session)
        self.stage7_repo = DatasetRepository(session)
        self.record_repo = DatasetIndexRepository(session)

    async def require_owned_dataset(
        self, dataset_id: uuid.UUID, current_user: User
    ) -> EvaluationDataset:
        ds = await self.repo.get_by_id(dataset_id)
        if ds is None:
            raise NotFoundError(
                "Evaluation dataset not found.", error_code="EVALUATION_DATASET_NOT_FOUND"
            )
        if ds.user_id != current_user.id:
            raise ForbiddenError(
                "You do not have permission to access this evaluation dataset.",
                error_code="EVALUATION_DATASET_ACCESS_DENIED",
            )
        return ds

    async def create_dataset(
        self,
        payload: CreateEvaluationDatasetRequest,
        current_user: User,
    ) -> EvaluationDatasetDetailResponse:
        """Create an evaluation dataset from manual items or a deterministic Stage 7 slice."""
        raw_entries: list[tuple[CreateEvaluationExampleItem, dict]] = []
        source_type = "manual"

        if payload.source_dataset_id is not None:
            source_type = "stage7_import"
            src = await self.stage7_repo.get_by_id_raw(payload.source_dataset_id)
            if src is None:
                raise NotFoundError(
                    "Source dataset not found.", error_code="DATASET_NOT_FOUND"
                )
            if src.user_id != current_user.id:
                raise ForbiddenError(
                    "You do not have permission to import another user's dataset.",
                    error_code="DATASET_ACCESS_DENIED",
                )
            records = await self.record_repo.list_records_for_dataset(src.id, current_user.id)
            if not records:
                raise BadRequestError(
                    "Selected source dataset has zero normalized records to import.",
                    error_code="EMPTY_SOURCE_DATASET",
                )

            ordered = list(records)
            if payload.split_ratio is not None:
                rng = random.Random(payload.split_seed or 42)
                rng.shuffle(ordered)
                eval_count = max(1, min(len(ordered), round(len(ordered) * payload.split_ratio)))
                ordered = ordered[:eval_count]

            for rec in ordered[: self.settings.EVAL_MAX_DATASET_EXAMPLES]:
                topic_val = (rec.topic or rec.title or "LinkedIn post topic").strip()
                prompt = f"Write a LinkedIn post about: {topic_val}"
                if rec.title and rec.title.strip() and rec.title.strip() != topic_val:
                    prompt += f" ({rec.title.strip()})"
                ref_post = (
                    rec.content.strip()
                    if payload.treat_stage7_content_as_reference and rec.content
                    else None
                )
                item = CreateEvaluationExampleItem(
                    prompt_text=prompt,
                    topic=topic_val,
                    target_audience=rec.audience or "Business Professionals",
                    writing_tone=rec.tone or "professional",
                    post_format="standard",
                    content_length="medium",
                    language="en",
                    keywords=[str(t) for t in (rec.hashtags or [])[:8]],
                    reference_post=ref_post,
                    reference_metadata={
                        "reference_explicitly_opted_in": bool(ref_post is not None),
                        "source_content_hash": rec.content_hash,
                    },
                )
                raw_entries.append(
                    (
                        item,
                        {
                            "source_dataset_id": src.id,
                            "source_record_id": rec.id,
                            "source_row_number": rec.source_row_number,
                        },
                    )
                )
        else:
            if not payload.examples:
                raise BadRequestError(
                    "Provide at least one evaluation example or a source_dataset_id.",
                    error_code="EMPTY_EVALUATION_DATASET",
                )
            for item in payload.examples[: self.settings.EVAL_MAX_DATASET_EXAMPLES]:
                raw_entries.append((item, {}))

        ds = EvaluationDataset(
            user_id=current_user.id,
            source_dataset_id=payload.source_dataset_id,
            name=payload.name,
            description=payload.description,
            source_type=source_type,
            split_seed=payload.split_seed if payload.source_dataset_id else None,
            split_ratio=payload.split_ratio if payload.source_dataset_id else None,
            total_examples=0,
            eligible_examples=0,
            excluded_examples=0,
            duplicates_removed=0,
            reference_count=0,
            metadata_json={"leakage_guard": "content_hash_deduplication_enabled"},
        )
        self.session.add(ds)
        await self.session.flush()

        created_examples = self._build_deduped_examples(ds, raw_entries, seen_hashes=set())
        self.session.add_all(created_examples)
        self._recompute_counts(ds, created_examples)

        await self.session.commit()
        await self.session.refresh(ds)
        stored_examples = await self.repo.list_examples(ds.id)
        return EvaluationDatasetDetailResponse(
            dataset=_to_dataset_response(ds),
            examples=[_to_example_response(ex) for ex in stored_examples],
        )

    async def add_examples(
        self,
        dataset_id: uuid.UUID,
        payload: AddEvaluationExamplesRequest,
        current_user: User,
    ) -> EvaluationDatasetDetailResponse:
        ds = await self.require_owned_dataset(dataset_id, current_user)
        existing = await self.repo.list_examples(ds.id)
        seen_hashes = {ex.content_hash for ex in existing}

        raw_entries = [(item, {}) for item in payload.examples]
        added = self._build_deduped_examples(ds, raw_entries, seen_hashes=seen_hashes)
        if added:
            self.session.add_all(added)
        all_examples = existing + added
        self._recompute_counts(ds, all_examples)
        await self.session.commit()
        await self.session.refresh(ds)
        refreshed = await self.repo.list_examples(ds.id)
        return EvaluationDatasetDetailResponse(
            dataset=_to_dataset_response(ds),
            examples=[_to_example_response(ex) for ex in refreshed],
        )

    async def list_datasets(self, current_user: User) -> list[EvaluationDatasetResponse]:
        rows = await self.repo.list_for_user(current_user.id)
        return [_to_dataset_response(row) for row in rows]

    async def get_dataset_detail(
        self, dataset_id: uuid.UUID, current_user: User
    ) -> EvaluationDatasetDetailResponse:
        ds = await self.require_owned_dataset(dataset_id, current_user)
        examples = await self.repo.list_examples(ds.id)
        return EvaluationDatasetDetailResponse(
            dataset=_to_dataset_response(ds),
            examples=[_to_example_response(ex) for ex in examples],
        )

    async def delete_dataset(
        self, dataset_id: uuid.UUID, current_user: User
    ) -> EvaluationDatasetDeleteResponse:
        ds = await self.require_owned_dataset(dataset_id, current_user)
        try:
            await self.session.delete(ds)
            await self.session.commit()
        except Exception as exc:
            await self.session.rollback()
            logger.exception("Failed deleting evaluation dataset %s: %s", dataset_id, exc)
            raise ServiceUnavailableError(
                "Could not delete evaluation dataset.",
                error_code="EVALUATION_DATASET_DELETE_ERROR",
            ) from exc
        return EvaluationDatasetDeleteResponse(
            dataset_id=dataset_id,
            deleted=True,
            detail="Evaluation dataset and associated examples deleted cleanly.",
        )

    @staticmethod
    def _build_deduped_examples(
        ds: EvaluationDataset,
        raw_entries: list[tuple[CreateEvaluationExampleItem, dict]],
        *,
        seen_hashes: set[str],
    ) -> list[EvaluationExample]:
        examples: list[EvaluationExample] = []
        dups = ds.duplicates_removed or 0
        for item, prov in raw_entries:
            topic_val = (item.topic or item.prompt_text[:120]).strip()
            h = _hash_example_key(item.prompt_text, topic_val, item.reference_post)
            if h in seen_hashes:
                dups += 1
                continue
            seen_hashes.add(h)
            ok, reason = _validate_item_eligibility(item)
            examples.append(
                EvaluationExample(
                    evaluation_dataset_id=ds.id,
                    user_id=ds.user_id,
                    source_dataset_id=prov.get("source_dataset_id"),
                    source_record_id=prov.get("source_record_id"),
                    source_row_number=prov.get("source_row_number"),
                    prompt_text=item.prompt_text,
                    topic=topic_val,
                    target_audience=item.target_audience,
                    writing_tone=item.writing_tone,
                    post_format=item.post_format,
                    content_length=item.content_length,
                    language=item.language,
                    keywords=item.keywords,
                    reference_post=item.reference_post,
                    reference_metadata=item.reference_metadata,
                    content_hash=h,
                    eligible=ok,
                    exclusion_reason=reason,
                )
            )
        ds.duplicates_removed = dups
        return examples

    @staticmethod
    def _recompute_counts(
        ds: EvaluationDataset, examples: list[EvaluationExample]
    ) -> None:
        ds.total_examples = len(examples)
        ds.eligible_examples = sum(1 for ex in examples if ex.eligible)
        ds.excluded_examples = sum(1 for ex in examples if not ex.eligible)
        ds.reference_count = sum(
            1 for ex in examples if ex.eligible and ex.reference_post and ex.reference_post.strip()
        )
