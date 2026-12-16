"""Corpus lexical & cross-output diversity evaluator (variation != quality)."""

from __future__ import annotations

from collections import Counter

from app.services.evaluation.base import MetricResult, tokenize_words


def compute_corpus_diversity(outputs: list[str]) -> MetricResult:
    """Compute Distinct-1, Distinct-2, repeated phrase rate & pairwise self-Jaccard."""
    non_empty = [text.strip() for text in outputs if text and text.strip()]
    if len(non_empty) < 2:
        return MetricResult(
            name="diversity",
            status="unavailable",
            score=None,
            subscores={"distinct_1": None, "distinct_2": None, "repeated_3gram_ratio": None},
            reason="At least 2 generated outputs are required to measure cross-post diversity.",
            method_label="distinct_n_and_pairwise_jaccard",
            limitation="Measures surface variation across outputs, not editorial quality or accuracy.",
        )

    all_unigrams: list[str] = []
    all_bigrams: list[tuple[str, str]] = []
    all_trigrams: list[tuple[str, str, str]] = []
    token_sets: list[set[str]] = []

    for text in non_empty:
        toks = tokenize_words(text)
        all_unigrams.extend(toks)
        token_sets.append(set(toks))
        all_bigrams.extend((toks[i], toks[i + 1]) for i in range(len(toks) - 1))
        all_trigrams.extend((toks[i], toks[i + 1], toks[i + 2]) for i in range(len(toks) - 2))

    if not all_unigrams:
        return MetricResult(
            name="diversity",
            status="unavailable",
            score=None,
            reason="Generated outputs contain zero alphabetic/numeric tokens.",
            method_label="distinct_n_and_pairwise_jaccard",
        )

    distinct_1 = round(len(set(all_unigrams)) / len(all_unigrams), 4)
    distinct_2 = round(
        (len(set(all_bigrams)) / len(all_bigrams)) if all_bigrams else 0.0, 4
    )

    trigram_counts = Counter(all_trigrams)
    repeated_trigrams = sum(cnt - 1 for cnt in trigram_counts.values() if cnt > 1)
    repeated_ratio = round(
        (repeated_trigrams / len(all_trigrams)) if all_trigrams else 0.0, 4
    )

    pairwise_jaccards: list[float] = []
    for i in range(len(token_sets)):
        for j in range(i + 1, len(token_sets)):
            union = len(token_sets[i] | token_sets[j])
            inter = len(token_sets[i] & token_sets[j])
            pairwise_jaccards.append((inter / union) if union > 0 else 0.0)
    mean_self_sim = round(
        sum(pairwise_jaccards) / len(pairwise_jaccards), 4
    ) if pairwise_jaccards else 0.0

    return MetricResult(
        name="diversity",
        status="computed",
        score=distinct_2,
        subscores={
            "distinct_1": distinct_1,
            "distinct_2": distinct_2,
            "repeated_3gram_ratio": repeated_ratio,
            "mean_pairwise_jaccard": mean_self_sim,
        },
        details={"output_count": len(non_empty), "total_tokens": len(all_unigrams)},
        method_label="distinct_n_and_pairwise_jaccard",
        limitation="High lexical variation does not automatically indicate relevance or high quality.",
    )
