"""Bounded evaluation run execution, metric aggregation, partial-failure safety & cancellation."""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    AppException,
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.core.logging import get_logger
from app.models.evaluation_benchmark import EvaluationResult, EvaluationRun
from app.models.user import User
from app.repositories.evaluation_repository import EvaluationDatasetRepository, EvaluationRunRepository
from app.schemas.evaluation import (
    CreateEvaluationRunRequest,
    EvaluationConfigValidateRequest,
    EvaluationConfigValidationResponse,
    EvaluationMethod,
    EvaluationMetricName,
    EvaluationResultResponse,
    EvaluationRunResponse,
    EvaluationRunResultsResponse,
)
from app.schemas.generation import GeneratePostRequest
from app.services.activity_service import ActivityService
from app.services.ai.generation_service import GenerationService
from app.services.ai.provider_factory import AIProviderFactory
from app.services.evaluation.diversity import compute_corpus_diversity
from app.services.evaluation.metric_registry import (
    evaluate_single_output_metrics,
    inspect_evaluation_capabilities,
)
from app.services.evaluation.performance import GenerationTelemetrySample, summarize_performance
from app.services.finetuning.local_inference import BaseLocalLoRAGenerator
from app.services.rag.embedding_service import BaseEmbeddingService

logger = get_logger(__name__)

_METHOD_TO_GENERATION_MODE = {
    "standard_llm": "standard",
    "rag_few_shot": "rag_few_shot",
    "local_lora": "local_lora",
}


def to_run_response(run: EvaluationRun) -> EvaluationRunResponse:
    return EvaluationRunResponse(
        id=run.id,
        user_id=run.user_id,
        evaluation_dataset_id=run.evaluation_dataset_id,
        run_name=run.run_name,
        status=run.status,
        selected_methods=list(run.selected_methods or []),
        selected_metrics=list(run.selected_metrics or []),
        config=dict(run.config_json or {}),
        examples_total=run.examples_total,
        examples_processed=run.examples_processed,
        examples_succeeded=run.examples_succeeded,
        examples_failed=run.examples_failed,
        metrics_summary=dict(run.metrics_summary or {}),
        provenance=dict(run.provenance_json or {}),
        error_message=run.error_message,
        started_at=run.started_at,
        completed_at=run.completed_at,
        cancelled_at=run.cancelled_at,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


def to_result_response(res: EvaluationResult) -> EvaluationResultResponse:
    return EvaluationResultResponse(
        id=res.id,
        evaluation_run_id=res.evaluation_run_id,
        evaluation_example_id=res.evaluation_example_id,
        generation_run_id=res.generation_run_id,
        method=res.method,
        provider=res.provider,
        model_name=res.model_name,
        adapter_id=res.adapter_id,
        status=res.status,
        generated_content=res.generated_content,
        hashtags=list(res.hashtags or []),
        metrics=dict(res.metrics_json or {}),
        latency_ms=res.latency_ms,
        retrieval_latency_ms=res.retrieval_latency_ms,
        prompt_tokens=res.prompt_tokens,
        completion_tokens=res.completion_tokens,
        total_tokens=res.total_tokens,
        estimated_cost_usd=res.estimated_cost_usd,
        error_code=res.error_code,
        error_message=res.error_message,
        created_at=res.created_at,
    )


class EvaluationRunnerService:
    """Validates, executes, persists, aggregates, and cancels Stage 10 evaluation runs."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        provider_factory: AIProviderFactory | None = None,
        embedding_service: BaseEmbeddingService | None = None,
        local_lora_generator: BaseLocalLoRAGenerator | None = None,
        has_provider_override: bool = False,
    ) -> None:
        self.session = session
        self.settings = settings
        self.provider_factory = provider_factory or AIProviderFactory(settings)
        self.embedding_service = embedding_service
        self.local_lora_generator = local_lora_generator
        self.has_provider_override = has_provider_override
        self.ds_repo = EvaluationDatasetRepository(session)
        self.run_repo = EvaluationRunRepository(session)

    async def validate_config(
        self,
        payload: EvaluationConfigValidateRequest,
        current_user: User,
    ) -> EvaluationConfigValidationResponse:
        ds = await self.ds_repo.get_by_id(payload.evaluation_dataset_id)
        if ds is None:
            raise NotFoundError(
                "Evaluation dataset not found.", error_code="EVALUATION_DATASET_NOT_FOUND"
            )
        if ds.user_id != current_user.id:
            raise ForbiddenError(
                "You do not have permission to access this evaluation dataset.",
                error_code="EVALUATION_DATASET_ACCESS_DENIED",
            )

        caps = await inspect_evaluation_capabilities(
            self.session,
            self.settings,
            current_user=current_user,
            embedding_service=self.embedding_service,
            has_provider_override=self.has_provider_override,
            local_lora_generator=self.local_lora_generator,
        )
        method_map = {m.method: m for m in caps.methods}
        metric_map = {m.metric: m for m in caps.metrics}

        runnable_methods: list[EvaluationMethod] = []
        blocked_methods: dict[str, str] = {}
        for method in dict.fromkeys(payload.methods):
            cap = method_map[method]
            if cap.available:
                runnable_methods.append(method)
            else:
                blocked_methods[method] = cap.reason or "Method is currently unavailable."

        available_metrics: list[EvaluationMetricName] = []
        unavailable_metrics: dict[str, str] = {}
        warnings: list[str] = []
        errors: list[str] = []

        if ds.eligible_examples <= 0:
            errors.append("Evaluation dataset contains zero eligible examples.")
        if payload.sample_limit > self.settings.EVAL_MAX_EXAMPLES_PER_RUN:
            warnings.append(
                f"Requested sample_limit={payload.sample_limit} exceeds max {self.settings.EVAL_MAX_EXAMPLES_PER_RUN} and will be capped."
            )

        for metric in dict.fromkeys(payload.metrics):
            mcap = metric_map[metric]
            if not mcap.available:
                unavailable_metrics[metric] = mcap.reason or "Metric unavailable."
            elif mcap.requires_reference and ds.reference_count == 0:
                unavailable_metrics[metric] = (
                    "Evaluation dataset contains zero examples with supplied reference posts."
                )
            else:
                available_metrics.append(metric)

        if not runnable_methods:
            errors.append(
                "None of the selected generation approaches are currently available."
            )
        if blocked_methods:
            for m, r in blocked_methods.items():
                warnings.append(f"Method '{m}' unavailable: {r}")

        return EvaluationConfigValidationResponse(
            valid=len(errors) == 0,
            runnable_methods=runnable_methods,
            blocked_methods=blocked_methods,
            available_metrics=available_metrics,
            unavailable_metrics=unavailable_metrics,
            warnings=warnings,
            errors=errors,
        )

    async def require_owned_run(
        self, run_id: uuid.UUID, current_user: User
    ) -> EvaluationRun:
        run = await self.run_repo.get_by_id(run_id)
        if run is None:
            raise NotFoundError("Evaluation run not found.", error_code="EVALUATION_RUN_NOT_FOUND")
        if run.user_id != current_user.id:
            raise ForbiddenError(
                "You do not have permission to access this evaluation run.",
                error_code="EVALUATION_ACCESS_DENIED",
            )
        return run

    async def list_runs(self, current_user: User) -> list[EvaluationRunResponse]:
        rows = await self.run_repo.list_for_user(current_user.id)
        return [to_run_response(r) for r in rows]

    async def get_run_results(
        self, run_id: uuid.UUID, current_user: User
    ) -> EvaluationRunResultsResponse:
        run = await self.require_owned_run(run_id, current_user)
        results = await self.run_repo.list_results_for_run(run.id)
        return EvaluationRunResultsResponse(
            run=to_run_response(run),
            results=[to_result_response(r) for r in results],
        )

    async def cancel_run(
        self, run_id: uuid.UUID, current_user: User
    ) -> EvaluationRunResponse:
        run = await self.require_owned_run(run_id, current_user)
        if run.status not in {"queued", "running"}:
            raise BadRequestError(
                f"Cannot cancel evaluation run in '{run.status}' status.",
                error_code="EVALUATION_RUN_NOT_CANCELLABLE",
            )
        now = datetime.now(timezone.utc)
        run.status = "cancelled"
        run.cancelled_at = now
        run.completed_at = now
        await ActivityService(self.session).record(
            user_id=current_user.id,
            event_type="evaluation_completed",
            resource_type="evaluation_run",
            resource_id=run.id,
            dedup_key=f"eval:{run.id}",
            metadata={"run_name": run.run_name, "status": run.status},
        )
        await self.session.commit()
        await self.session.refresh(run)
        return to_run_response(run)

    async def create_and_execute_run(
        self,
        payload: CreateEvaluationRunRequest,
        current_user: User,
    ) -> EvaluationRunResultsResponse:
        """Execute an evaluation run across selected methods & examples cleanly."""
        started_perf = time.perf_counter()
        validation = await self.validate_config(
            EvaluationConfigValidateRequest(
                evaluation_dataset_id=payload.evaluation_dataset_id,
                methods=payload.methods,
                metrics=payload.metrics,
                provider=payload.provider,
                rag_dataset_ids=payload.rag_dataset_ids,
                rag_top_k=payload.rag_top_k,
                rag_similarity_threshold=payload.rag_similarity_threshold,
                adapter_id=payload.adapter_id,
                sample_limit=payload.sample_limit,
            ),
            current_user,
        )
        if not validation.runnable_methods:
            raise ServiceUnavailableError(
                "; ".join(validation.errors)
                or "Selected evaluation generation methods are unavailable.",
                error_code="EVALUATION_METHODS_UNAVAILABLE",
            )

        ds = await self.ds_repo.get_by_id(payload.evaluation_dataset_id)
        assert ds is not None
        eligible_examples = await self.ds_repo.list_examples(ds.id, eligible_only=True)
        bounded_limit = min(payload.sample_limit, self.settings.EVAL_MAX_EXAMPLES_PER_RUN)
        target_examples = eligible_examples[:bounded_limit]
        if not target_examples:
            raise BadRequestError(
                "Evaluation dataset has no eligible examples.",
                error_code="NO_ELIGIBLE_EVALUATION_EXAMPLES",
            )

        selected_methods = list(dict.fromkeys(payload.methods))
        selected_metrics = list(dict.fromkeys(payload.metrics))
        now = datetime.now(timezone.utc)

        run = EvaluationRun(
            user_id=current_user.id,
            evaluation_dataset_id=ds.id,
            run_name=payload.run_name,
            status="running",
            selected_methods=selected_methods,
            selected_metrics=selected_metrics,
            config_json={
                "provider": payload.provider,
                "rag_dataset_ids": [str(x) for x in (payload.rag_dataset_ids or [])],
                "rag_top_k": payload.rag_top_k,
                "rag_similarity_threshold": payload.rag_similarity_threshold,
                "adapter_id": str(payload.adapter_id) if payload.adapter_id else None,
                "sample_limit": bounded_limit,
                "blocked_methods": validation.blocked_methods,
            },
            examples_total=len(target_examples) * len(selected_methods),
            examples_processed=0,
            examples_succeeded=0,
            examples_failed=0,
            metrics_summary={},
            provenance_json={
                "evaluation_dataset_name": ds.name,
                "source_dataset_id": str(ds.source_dataset_id) if ds.source_dataset_id else None,
                "split_seed": ds.split_seed,
                "split_ratio": ds.split_ratio,
                "reference_count": ds.reference_count,
                "cost_estimation_enabled": self.settings.EVAL_ENABLE_COST_ESTIMATION,
            },
            started_at=now,
        )
        self.session.add(run)
        await ActivityService(self.session).record(
            user_id=current_user.id,
            event_type="evaluation_completed",
            resource_type="evaluation_run",
            resource_id=run.id,
            dedup_key=f"eval:{run.id}",
            metadata={"run_name": run.run_name, "status": run.status},
        )
        await self.session.commit()
        await self.session.refresh(run)

        gen_service = GenerationService(
            self.session,
            self.settings,
            provider_factory=self.provider_factory,
            rate_limiter=None,
            embedding_service=self.embedding_service,
            local_lora_generator=self.local_lora_generator,
        )

        persisted_results: list[EvaluationResult] = []
        succeeded_count = 0
        failed_or_unavailable_count = 0
        processed_count = 0

        for method in selected_methods:
            block_reason = validation.blocked_methods.get(method)
            for example in target_examples:
                # Respect cancellation mid-run cleanly
                await self.session.refresh(run)
                if run.status == "cancelled":
                    break

                processed_count += 1
                if block_reason is not None:
                    res = EvaluationResult(
                        evaluation_run_id=run.id,
                        evaluation_example_id=example.id,
                        user_id=current_user.id,
                        method=method,
                        status="unavailable",
                        hashtags=[],
                        metrics_json={},
                        error_code="METHOD_UNAVAILABLE",
                        error_message=block_reason,
                    )
                    self.session.add(res)
                    persisted_results.append(res)
                    failed_or_unavailable_count += 1
                    continue

                try:
                    gen_mode = _METHOD_TO_GENERATION_MODE[method]
                    gen_req = GeneratePostRequest(
                        topic=example.topic,
                        description=example.prompt_text,
                        target_audience=example.target_audience,
                        tone=(example.writing_tone or "professional"),  # type: ignore[arg-type]
                        post_format=(example.post_format or "standard"),  # type: ignore[arg-type]
                        length=(example.content_length or "medium"),  # type: ignore[arg-type]
                        keywords=list(example.keywords or []),
                        call_to_action=None,
                        provider=payload.provider if method != "local_lora" else None,
                        include_hashtags=True,
                        include_emojis=False,
                        generation_mode=gen_mode,  # type: ignore[arg-type]
                        dataset_ids=payload.rag_dataset_ids if method == "rag_few_shot" else None,
                        retrieval_top_k=payload.rag_top_k if method == "rag_few_shot" else None,
                        similarity_threshold=(
                            payload.rag_similarity_threshold if method == "rag_few_shot" else None
                        ),
                        adapter_id=payload.adapter_id if method == "local_lora" else None,
                    )
                    generated = await gen_service.generate_single(gen_req, current_user)
                    metric_map = evaluate_single_output_metrics(
                        generated_text=generated.content,
                        prompt_text=example.prompt_text,
                        topic=example.topic,
                        keywords=list(example.keywords or []),
                        reference_text=example.reference_post,
                        language=example.language,
                        selected_metrics=selected_metrics,
                        settings=self.settings,
                        embedding_service=self.embedding_service,
                    )
                    p_tok = generated.generation_metadata.prompt_tokens
                    c_tok = generated.generation_metadata.completion_tokens
                    tot_tok = (
                        (p_tok or 0) + (c_tok or 0)
                        if (p_tok is not None or c_tok is not None)
                        else None
                    )
                    ret_lat = (
                        generated.generation_metadata.retrieval_summary.retrieval_latency_ms
                        if generated.generation_metadata.retrieval_summary is not None
                        else None
                    )
                    res = EvaluationResult(
                        evaluation_run_id=run.id,
                        evaluation_example_id=example.id,
                        user_id=current_user.id,
                        generation_run_id=generated.generation_id,
                        method=method,
                        provider=generated.provider,
                        model_name=generated.model,
                        adapter_id=generated.generation_metadata.adapter_id,
                        status="completed",
                        generated_content=generated.content,
                        hashtags=list(generated.hashtags or []),
                        metrics_json=metric_map,
                        latency_ms=generated.generation_metadata.latency_ms,
                        retrieval_latency_ms=ret_lat,
                        prompt_tokens=p_tok,
                        completion_tokens=c_tok,
                        total_tokens=tot_tok,
                        estimated_cost_usd=None,
                    )
                    succeeded_count += 1
                except AppException as exc:
                    res = EvaluationResult(
                        evaluation_run_id=run.id,
                        evaluation_example_id=example.id,
                        user_id=current_user.id,
                        method=method,
                        status="failed",
                        hashtags=[],
                        metrics_json={},
                        error_code=exc.error_code,
                        error_message=exc.detail[:400],
                    )
                    failed_or_unavailable_count += 1
                except Exception as exc:
                    logger.warning("Evaluation example failed safely (%s): %s", method, exc)
                    res = EvaluationResult(
                        evaluation_run_id=run.id,
                        evaluation_example_id=example.id,
                        user_id=current_user.id,
                        method=method,
                        status="failed",
                        hashtags=[],
                        metrics_json={},
                        error_code="EVALUATION_GENERATION_FAILED",
                        error_message="Generation failed while evaluating example.",
                    )
                    failed_or_unavailable_count += 1

                self.session.add(res)
                persisted_results.append(res)

        eval_ms = max(0, int((time.perf_counter() - started_perf) * 1000))
        summary = self._build_metrics_summary(
            selected_methods=selected_methods,
            selected_metrics=selected_metrics,
            results=persisted_results,
            eval_processing_ms=eval_ms,
        )

        run.examples_processed = processed_count
        run.examples_succeeded = succeeded_count
        run.examples_failed = failed_or_unavailable_count
        run.metrics_summary = summary
        if run.status != "cancelled":
            run.completed_at = datetime.now(timezone.utc)
            if succeeded_count == 0:
                run.status = "failed"
                run.error_message = "All evaluation attempts failed or were unavailable."
            elif failed_or_unavailable_count > 0:
                run.status = "partially_completed"
            else:
                run.status = "completed"

        await ActivityService(self.session).record(
            user_id=current_user.id,
            event_type="evaluation_completed",
            resource_type="evaluation_run",
            resource_id=run.id,
            dedup_key=f"eval:{run.id}",
            metadata={"run_name": run.run_name, "status": run.status},
        )
        await self.session.commit()
        await self.session.refresh(run)
        final_results = await self.run_repo.list_results_for_run(run.id)
        return EvaluationRunResultsResponse(
            run=to_run_response(run),
            results=[to_result_response(r) for r in final_results],
        )

    def _build_metrics_summary(
        self,
        *,
        selected_methods: list[str],
        selected_metrics: list[str],
        results: list[EvaluationResult],
        eval_processing_ms: int,
    ) -> dict[str, Any]:
        per_method: dict[str, Any] = {}
        for method in selected_methods:
            m_results = [r for r in results if r.method == method]
            completed = [r for r in m_results if r.status == "completed" and r.generated_content]
            metric_avgs: dict[str, float | None] = {}
            sample_counts: dict[str, int] = {}
            unavailable_reasons: dict[str, str] = {}

            for metric in selected_metrics:
                if metric == "diversity":
                    div = compute_corpus_diversity(
                        [r.generated_content or "" for r in completed]
                    )
                    metric_avgs["diversity"] = div.score
                    metric_avgs["distinct_1"] = div.subscores.get("distinct_1")
                    metric_avgs["distinct_2"] = div.subscores.get("distinct_2")
                    sample_counts["diversity"] = len(completed)
                    if div.status == "unavailable" and div.reason:
                        unavailable_reasons["diversity"] = div.reason
                    continue

                if metric == "performance":
                    samples = [
                        GenerationTelemetrySample(
                            latency_ms=r.latency_ms,
                            retrieval_latency_ms=r.retrieval_latency_ms,
                            prompt_tokens=r.prompt_tokens,
                            completion_tokens=r.completion_tokens,
                            total_tokens=r.total_tokens,
                            estimated_cost_usd=r.estimated_cost_usd,
                        )
                        for r in completed
                    ]
                    perf = summarize_performance(
                        samples,
                        settings=self.settings,
                        evaluation_processing_ms=eval_processing_ms,
                    )
                    metric_avgs["avg_latency_ms"] = perf.subscores.get("avg_latency_ms")
                    metric_avgs["avg_retrieval_latency_ms"] = perf.subscores.get(
                        "avg_retrieval_latency_ms"
                    )
                    metric_avgs["total_tokens"] = perf.subscores.get("total_tokens")
                    metric_avgs["estimated_cost_usd"] = None
                    sample_counts["performance"] = len(completed)
                    if perf.status == "unavailable" and perf.reason:
                        unavailable_reasons["performance"] = perf.reason
                    continue

                computed_scores: list[float] = []
                subscore_buckets: dict[str, list[float]] = {}
                first_unavail_reason: str | None = None

                for r in completed:
                    entry = (r.metrics_json or {}).get(metric)
                    if not isinstance(entry, dict):
                        continue
                    if entry.get("status") == "computed" and entry.get("score") is not None:
                        computed_scores.append(float(entry["score"]))
                        for sk, sv in (entry.get("subscores") or {}).items():
                            if sv is not None:
                                subscore_buckets.setdefault(sk, []).append(float(sv))
                    elif first_unavail_reason is None and entry.get("reason"):
                        first_unavail_reason = str(entry["reason"])

                sample_counts[metric] = len(computed_scores)
                if computed_scores:
                    metric_avgs[metric] = round(sum(computed_scores) / len(computed_scores), 4)
                    for sk, svals in subscore_buckets.items():
                        metric_avgs[sk] = round(sum(svals) / len(svals), 4)
                else:
                    metric_avgs[metric] = None
                    unavailable_reasons[metric] = (
                        first_unavail_reason or f"No computed samples for '{metric}'."
                    )

            per_method[method] = {
                "completed_count": len(completed),
                "failed_count": sum(1 for r in m_results if r.status == "failed"),
                "unavailable_count": sum(1 for r in m_results if r.status == "unavailable"),
                "metric_averages": metric_avgs,
                "metric_sample_counts": sample_counts,
                "unavailable_reasons": unavailable_reasons,
            }

        return {
            "evaluation_processing_ms": eval_processing_ms,
            "methods": per_method,
        }
