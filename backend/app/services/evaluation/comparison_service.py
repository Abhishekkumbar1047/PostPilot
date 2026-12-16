"""Fair multi-method evaluation comparison builder enforcing comparability guarantees."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.user import User
from app.repositories.evaluation_repository import EvaluationDatasetRepository, EvaluationRunRepository
from app.schemas.evaluation import (
    AlignedExampleComparison,
    CompareEvaluationRequest,
    CompareEvaluationResponse,
    MethodComparisonSummary,
)
from app.services.evaluation.evaluation_runner import to_result_response
from app.services.evaluation.human_review import _DIMENSIONS


class ComparisonService:
    """Compares methods inside an owned run strictly on aligned example subsets."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.run_repo = EvaluationRunRepository(session)
        self.ds_repo = EvaluationDatasetRepository(session)

    async def compare(
        self, payload: CompareEvaluationRequest, current_user: User
    ) -> CompareEvaluationResponse:
        run = await self.run_repo.get_by_id(payload.run_id)
        if run is None:
            raise NotFoundError(
                "Evaluation run not found.", error_code="EVALUATION_RUN_NOT_FOUND"
            )
        if run.user_id != current_user.id:
            raise ForbiddenError(
                "You do not have permission to compare this evaluation run.",
                error_code="EVALUATION_ACCESS_DENIED",
            )

        results = await self.run_repo.list_results_for_run(run.id)
        reviews = await self.run_repo.list_reviews_for_run(run.id)
        examples_by_id = {}
        if run.evaluation_dataset_id is not None:
            for ex in await self.ds_repo.list_examples(run.evaluation_dataset_id):
                examples_by_id[ex.id] = ex

        methods = list(payload.methods or run.selected_methods or [])
        run_summary_methods = (run.metrics_summary or {}).get("methods") or {}

        reviews_by_result: dict = {}
        for rev in reviews:
            reviews_by_result.setdefault(rev.evaluation_result_id, []).append(rev)

        method_summaries: list[MethodComparisonSummary] = []
        completed_example_sets: dict[str, set] = {}

        for method in methods:
            m_results = [r for r in results if r.method == method]
            completed = [r for r in m_results if r.status == "completed"]
            completed_example_sets[method] = {r.evaluation_example_id for r in completed}

            providers = sorted({r.provider for r in completed if r.provider})
            models = sorted({r.model_name for r in completed if r.model_name})
            latencies = [r.latency_ms for r in completed if r.latency_ms is not None]
            tokens = [r.total_tokens for r in completed if r.total_tokens is not None]

            summary_block = run_summary_methods.get(method) or {}
            m_reviews = [
                rev
                for r in completed
                for rev in reviews_by_result.get(r.id, [])
            ]
            review_avgs: dict[str, float] = {}
            if m_reviews:
                for dim in _DIMENSIONS:
                    review_avgs[dim] = round(
                        sum(float(getattr(rv, dim)) for rv in m_reviews) / len(m_reviews), 2
                    )

            method_summaries.append(
                MethodComparisonSummary(
                    method=method,
                    completed_count=len(completed),
                    failed_count=sum(1 for r in m_results if r.status == "failed"),
                    unavailable_count=sum(1 for r in m_results if r.status == "unavailable"),
                    providers=providers,
                    models=models,
                    avg_latency_ms=(
                        round(sum(latencies) / len(latencies), 2) if latencies else None
                    ),
                    total_tokens=int(sum(tokens)) if tokens else None,
                    estimated_cost_usd=None,
                    metric_averages=dict(summary_block.get("metric_averages") or {}),
                    metric_sample_counts=dict(summary_block.get("metric_sample_counts") or {}),
                    unavailable_metrics=dict(summary_block.get("unavailable_reasons") or {}),
                    human_review_count=len(m_reviews),
                    human_review_averages=review_avgs,
                )
            )

        # Build aligned side-by-side outputs keyed by example
        by_example: dict = {}
        for r in results:
            if r.method not in methods:
                continue
            by_example.setdefault(r.evaluation_example_id, {})[r.method] = to_result_response(r)

        aligned_examples: list[AlignedExampleComparison] = []
        for ex_id, outputs_map in by_example.items():
            ex = examples_by_id.get(ex_id)
            aligned_examples.append(
                AlignedExampleComparison(
                    evaluation_example_id=ex_id,
                    prompt_text=ex.prompt_text if ex else None,
                    topic=ex.topic if ex else None,
                    reference_post=ex.reference_post if ex else None,
                    outputs_by_method=outputs_map,
                )
            )

        notes: list[str] = []
        runnable_Completed = [ms for ms in method_summaries if ms.completed_count > 0]
        if len(runnable_Completed) < 2:
            comparable = False
            notes.append(
                "At least 2 generation methods with completed outputs are required for side-by-side comparison."
            )
        else:
            sets = [completed_example_sets[ms.method] for ms in runnable_Completed]
            identical_samples = all(s == sets[0] for s in sets[1:]) and len(sets[0]) > 0
            comparable = identical_samples
            if not identical_samples:
                counts_desc = ", ".join(f"{ms.method}={ms.completed_count}" for ms in runnable_Completed)
                notes.append(
                    f"Methods have differing completed example counts ({counts_desc}); interpret differences cautiously without declaring an automatic winner."
                )

        if any(ms.unavailable_count > 0 for ms in method_summaries):
            notes.append(
                "One or more selected methods were unavailable; missing scores are left blank rather than substituted."
            )

        # Document configuration asymmetry explicitly (provider / RAG / LoRA adapter)
        if "rag_few_shot" in methods and "standard_llm" in methods:
            notes.append(
                "Standard LLM vs RAG Few-Shot shares the base prompt & evaluation examples while RAG adds retrieved dataset context."
            )

        return CompareEvaluationResponse(
            run_id=run.id,
            run_name=run.run_name,
            run_status=run.status,
            comparable=comparable,
            comparability_notes=notes,
            winner_declaration=None,
            method_summaries=method_summaries,
            aligned_examples=aligned_examples,
        )
