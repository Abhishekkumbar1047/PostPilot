"""Deterministic non-LLM topic, keyword, and optional reference relevance evaluator."""

from __future__ import annotations

from app.services.evaluation.base import MetricResult, tokenize_words

_STOPWORDS = frozenset(
    {
        "the", "and", "for", "that", "with", "this", "from", "your", "are", "was", "have",
        "not", "but", "you", "all", "can", "into", "more", "what", "when", "how", "why",
        "about", "over", "their", "they", "will", "just", "than", "then", "also", "only",
    }
)


def _meaningful_terms(text: str) -> set[str]:
    return {
        tok.lstrip("#")
        for tok in tokenize_words(text)
        if len(tok.lstrip("#")) >= 3 and tok.lstrip("#") not in _STOPWORDS
    }


def compute_relevance(
    generated_text: str,
    *,
    topic: str,
    prompt_text: str,
    keywords: list[str] | None = None,
    reference_text: str | None = None,
) -> MetricResult:
    """Compute deterministic lexical alignment against topic/prompt/keywords (no LLM judge)."""
    gen_terms = _meaningful_terms(generated_text)
    if not gen_terms:
        return MetricResult(
            name="relevance",
            status="unavailable",
            score=None,
            reason="Generated post contains no meaningful terms to evaluate relevance.",
            method_label="deterministic_lexical_topic_alignment",
            limitation="Deterministic lexical overlap only (not an LLM semantic judge).",
        )

    topic_terms = _meaningful_terms(f"{topic} {prompt_text}")
    topic_overlap = (
        len(gen_terms & topic_terms) / len(topic_terms) if topic_terms else 0.0
    )

    clean_keywords = [kw.strip().lower().lstrip("#") for kw in (keywords or []) if kw.strip()]
    gen_lower = generated_text.lower()
    if clean_keywords:
        kw_hits = sum(1 for kw in clean_keywords if kw in gen_lower)
        kw_score = kw_hits / len(clean_keywords)
        combined = (0.7 * topic_overlap) + (0.3 * kw_score)
    else:
        kw_score = None
        combined = topic_overlap

    ref_overlap: float | None = None
    if reference_text and reference_text.strip():
        ref_terms = _meaningful_terms(reference_text)
        if ref_terms:
            ref_overlap = round(len(gen_terms & ref_terms) / len(ref_terms), 4)
            combined = (0.7 * combined) + (0.3 * ref_overlap)

    score = round(min(1.0, max(0.0, combined)), 4)
    return MetricResult(
        name="relevance",
        status="computed",
        score=score,
        subscores={
            "topic_term_recall": round(topic_overlap, 4),
            "keyword_coverage": round(kw_score, 4) if kw_score is not None else None,
            "reference_term_recall": ref_overlap,
        },
        details={
            "llm_judge_used": False,
            "topic_terms_count": len(topic_terms),
            "matched_topic_terms": len(gen_terms & topic_terms),
        },
        method_label="deterministic_lexical_topic_alignment",
        limitation="Deterministic keyword/topic overlap only; no LLM-as-a-judge evaluation executed.",
    )
