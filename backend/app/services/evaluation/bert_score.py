"""Capability-gated BERTScore evaluator (strictly zero silent downloads or substitution)."""

from __future__ import annotations

import importlib.util

from app.core.config import Settings
from app.services.evaluation.base import MetricResult


def is_bertscore_available(settings: Settings) -> tuple[bool, str | None]:
    """Detect whether `bert_score` and its configured local model weights are usable offline."""
    if importlib.util.find_spec("bert_score") is None:
        return (
            False,
            "Optional package 'bert_score' is not installed in the backend environment.",
        )
    if not settings.EVAL_ALLOW_AUTO_MODEL_DOWNLOAD:
        try:
            from huggingface_hub import try_to_load_from_cache

            cached = try_to_load_from_cache(
                repo_id=settings.EVAL_BERTSCORE_MODEL, filename="config.json"
            )
            if cached is None:
                return (
                    False,
                    f"BERTScore model '{settings.EVAL_BERTSCORE_MODEL}' is not cached locally and automatic weight downloads are disabled.",
                )
        except Exception:
            return (
                False,
                f"Unable to verify local cache for BERTScore model '{settings.EVAL_BERTSCORE_MODEL}'.",
            )
    return True, None


def compute_bert_score(
    generated_text: str,
    reference_text: str | None,
    *,
    settings: Settings,
) -> MetricResult:
    """Compute BERTScore F1 only when optional dependency, cached model, and reference exist."""
    if not reference_text or not reference_text.strip():
        return MetricResult(
            name="bert_score",
            status="unavailable",
            score=None,
            reason="Reference post text is required to compute BERTScore.",
            method_label=f"bert_score:{settings.EVAL_BERTSCORE_MODEL}",
            limitation="Requires optional bert-score package and locally cached transformer weights.",
        )

    available, block_reason = is_bertscore_available(settings)
    if not available:
        return MetricResult(
            name="bert_score",
            status="unavailable",
            score=None,
            reason=block_reason,
            method_label=f"bert_score:{settings.EVAL_BERTSCORE_MODEL}",
            limitation="Never substituted with another metric when BERTScore is unavailable.",
        )

    try:
        from bert_score import score as bert_score_fn

        p, r, f1 = bert_score_fn(
            [generated_text],
            [reference_text],
            model_type=settings.EVAL_BERTSCORE_MODEL,
            device="cpu",
            verbose=False,
        )
        p_val = round(float(p[0]), 4)
        r_val = round(float(r[0]), 4)
        f1_val = round(float(f1[0]), 4)
        return MetricResult(
            name="bert_score",
            status="computed",
            score=f1_val,
            subscores={"precision": p_val, "recall": r_val, "f1": f1_val},
            method_label=f"bert_score:{settings.EVAL_BERTSCORE_MODEL}",
            limitation="Automated contextual token similarity; sensitive to domain phrasing shifts.",
        )
    except Exception:
        return MetricResult(
            name="bert_score",
            status="unavailable",
            score=None,
            reason="BERTScore computation failed cleanly without network fallback.",
            method_label=f"bert_score:{settings.EVAL_BERTSCORE_MODEL}",
            limitation="Requires locally loadable transformer weights.",
        )
