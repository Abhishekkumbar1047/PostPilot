"""Operational performance telemetry aggregator (never fabricates pricing or tokens)."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings
from app.services.evaluation.base import MetricResult


@dataclass(slots=True)
class GenerationTelemetrySample:
    latency_ms: int | None
    retrieval_latency_ms: int | None
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    estimated_cost_usd: float | None = None


def summarize_performance(
    samples: list[GenerationTelemetrySample],
    *,
    settings: Settings,
    evaluation_processing_ms: int | None = None,
) -> MetricResult:
    """Aggregate actual latency and token usage cleanly without inventing costs."""
    if not samples:
        return MetricResult(
            name="performance",
            status="unavailable",
            score=None,
            reason="No completed generations to measure latency or token usage.",
            method_label="observed_runtime_telemetry",
        )

    latencies = [s.latency_ms for s in samples if s.latency_ms is not None]
    retrieval_lats = [s.retrieval_latency_ms for s in samples if s.retrieval_latency_ms is not None]
    prompt_toks = [s.prompt_tokens for s in samples if s.prompt_tokens is not None]
    comp_toks = [s.completion_tokens for s in samples if s.completion_tokens is not None]
    total_toks = [s.total_tokens for s in samples if s.total_tokens is not None]

    avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else None
    avg_retrieval = (
        round(sum(retrieval_lats) / len(retrieval_lats), 2) if retrieval_lats else None
    )
    sum_prompt = int(sum(prompt_toks)) if prompt_toks else None
    sum_comp = int(sum(comp_toks)) if comp_toks else None
    sum_total = int(sum(total_toks)) if total_toks else None

    return MetricResult(
        name="performance",
        status="computed" if avg_latency is not None else "unavailable",
        score=avg_latency,
        subscores={
            "avg_latency_ms": avg_latency,
            "avg_retrieval_latency_ms": avg_retrieval,
            "total_prompt_tokens": float(sum_prompt) if sum_prompt is not None else None,
            "total_completion_tokens": float(sum_comp) if sum_comp is not None else None,
            "total_tokens": float(sum_total) if sum_total is not None else None,
            "estimated_cost_usd": None,
        },
        details={
            "sample_count": len(samples),
            "cost_status": (
                "unavailable_no_verified_pricing"
                if not settings.EVAL_ENABLE_COST_ESTIMATION
                else "unavailable_provider_rate_missing"
            ),
            "evaluation_processing_ms": evaluation_processing_ms,
        },
        method_label="observed_runtime_telemetry",
        limitation="Cost estimation omitted unless verified per-model pricing applies; latency reflects test/runtime execution.",
    )
