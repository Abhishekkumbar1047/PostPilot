"""Deterministic reference-based ROUGE-1, ROUGE-2, and ROUGE-L (LCS F1) evaluators."""

from __future__ import annotations

from collections import Counter

from app.services.evaluation.base import MetricResult, tokenize_words


def _ngram_f1(hyp: list[str], ref: list[str], n: int) -> float:
    if len(hyp) < n or len(ref) < n:
        return 0.0
    hyp_counts = Counter(tuple(hyp[i : i + n]) for i in range(len(hyp) - n + 1))
    ref_counts = Counter(tuple(ref[i : i + n]) for i in range(len(ref) - n + 1))
    overlap = sum(min(cnt, ref_counts[ng]) for ng, cnt in hyp_counts.items())
    if overlap == 0:
        return 0.0
    precision = overlap / sum(hyp_counts.values())
    recall = overlap / sum(ref_counts.values())
    return (2.0 * precision * recall) / (precision + recall)


def _lcs_length(seq_a: list[str], seq_b: list[str]) -> int:
    if not seq_a or not seq_b:
        return 0
    # Bound sequence length cleanly against oversized inputs
    a = seq_a[:1200]
    b = seq_b[:1200]
    prev = [0] * (len(b) + 1)
    for tok_a in a:
        curr = [0] * (len(b) + 1)
        for j, tok_b in enumerate(b, start=1):
            if tok_a == tok_b:
                curr[j] = prev[j - 1] + 1
            else:
                curr[j] = curr[j - 1] if curr[j - 1] >= prev[j] else prev[j]
        prev = curr
    return prev[-1]


def compute_rouge(generated_text: str, reference_text: str | None) -> MetricResult:
    """Compute ROUGE-1, ROUGE-2, and ROUGE-L F1 scores against supplied reference text."""
    if not reference_text or not reference_text.strip():
        return MetricResult(
            name="rouge",
            status="unavailable",
            score=None,
            subscores={"rouge_1": None, "rouge_2": None, "rouge_l": None},
            reason="Reference post text is required to compute ROUGE-1/2/L.",
            method_label="rouge_f1_overlap",
            limitation="Surface lexical recall/overlap metric; synonyms outside reference wording are unrewarded.",
        )

    hyp = tokenize_words(generated_text)
    ref = tokenize_words(reference_text)
    if not hyp or not ref:
        return MetricResult(
            name="rouge",
            status="unavailable",
            score=None,
            subscores={"rouge_1": None, "rouge_2": None, "rouge_l": None},
            reason="Non-empty candidate and reference tokens are required for ROUGE.",
            method_label="rouge_f1_overlap",
            limitation="Surface lexical recall/overlap metric; synonyms outside reference wording are unrewarded.",
        )

    r1 = round(_ngram_f1(hyp, ref, 1), 4)
    r2 = round(_ngram_f1(hyp, ref, 2), 4)
    lcs = _lcs_length(hyp, ref)
    if lcs == 0:
        rl = 0.0
    else:
        p_lcs = lcs / min(len(hyp), 1200)
        r_lcs = lcs / min(len(ref), 1200)
        rl = round((2.0 * p_lcs * r_lcs) / (p_lcs + r_lcs), 4)

    return MetricResult(
        name="rouge",
        status="computed",
        score=rl,
        subscores={"rouge_1": r1, "rouge_2": r2, "rouge_l": rl},
        details={"lcs_tokens": lcs, "hypothesis_tokens": len(hyp), "reference_tokens": len(ref)},
        method_label="rouge_f1_overlap",
        limitation="Measures structural/lexical token overlap against reference; does not replace human review.",
    )
