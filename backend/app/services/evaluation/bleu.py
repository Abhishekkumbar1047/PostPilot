"""Deterministic reference-based BLEU-4 evaluator using modified n-gram precision."""

from __future__ import annotations

import math
from collections import Counter

from app.services.evaluation.base import MetricResult, tokenize_words


def _ngrams(tokens: list[str], n: int) -> Counter[tuple[str, ...]]:
    if len(tokens) < n:
        return Counter()
    return Counter(tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1))


def compute_bleu(generated_text: str, reference_text: str | None) -> MetricResult:
    """Compute smoothed sentence BLEU-4 strictly when valid reference text is provided."""
    if not reference_text or not reference_text.strip():
        return MetricResult(
            name="bleu",
            status="unavailable",
            score=None,
            reason="Reference post text is required to compute BLEU.",
            method_label="papineni_bleu4_add1_smoothed",
            limitation="Lexical overlap metric only; does not measure semantic accuracy or creativity.",
        )

    hyp = tokenize_words(generated_text)
    ref = tokenize_words(reference_text)
    if not hyp or not ref:
        return MetricResult(
            name="bleu",
            status="unavailable",
            score=None,
            reason="Non-empty candidate and reference tokens are required for BLEU.",
            method_label="papineni_bleu4_add1_smoothed",
            limitation="Lexical overlap metric only; does not measure semantic accuracy or creativity.",
        )

    precisions: list[float] = []
    per_order: dict[str, float | None] = {}
    for n in range(1, 5):
        hyp_ngrams = _ngrams(hyp, n)
        ref_ngrams = _ngrams(ref, n)
        total = sum(hyp_ngrams.values())
        clipped = sum(min(count, ref_ngrams[ng]) for ng, count in hyp_ngrams.items())
        # Standard add-1 smoothing for n >= 2 so short single LinkedIn posts don't collapse to 0
        if n == 1:
            p = (clipped / total) if total > 0 else 0.0
        else:
            p = (clipped + 1.0) / (total + 1.0)
        precisions.append(max(p, 1e-12))
        per_order[f"precision_{n}"] = round(p, 4)

    c = len(hyp)
    r = len(ref)
    bp = 1.0 if c > r else math.exp(1.0 - (r / c))
    log_avg = sum(math.log(p) for p in precisions) / 4.0
    bleu = bp * math.exp(log_avg)
    score = round(min(1.0, max(0.0, bleu)), 4)

    return MetricResult(
        name="bleu",
        status="computed",
        score=score,
        subscores={"bleu_4": score, **per_order},
        details={"brevity_penalty": round(bp, 4), "hypothesis_tokens": c, "reference_tokens": r},
        method_label="papineni_bleu4_add1_smoothed",
        limitation="Lexical n-gram overlap only; does not guarantee semantic quality or style.",
    )
