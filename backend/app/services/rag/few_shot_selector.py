"""Few-shot exemplar selector balancing semantic similarity, metadata fit, and diversity."""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.services.rag.relevance_filter import HydratedCandidate


@dataclass(slots=True)
class SelectedExemplar:
    """Final ranked exemplar selected for prompt construction and provenance output."""

    candidate: HydratedCandidate
    rank_position: int
    similarity_score: float
    combined_score: float


def _normalized_overlap(target: str | None, value: str | None) -> bool:
    if not target or not value:
        return False
    a = target.strip().lower().replace("_", " ")
    b = value.strip().lower().replace("_", " ")
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    tokens_a = {tok for tok in a.split() if len(tok) >= 3}
    tokens_b = {tok for tok in b.split() if len(tok) >= 3}
    return bool(tokens_a & tokens_b)


def _compute_combined_score(
    candidate: HydratedCandidate,
    *,
    topic: str,
    target_audience: str | None,
    tone: str | None,
) -> float:
    """Compute bounded metadata alignment + engagement tie-breaker on top of cosine score."""
    bonus = 0.0
    record = candidate.record
    if _normalized_overlap(tone, record.tone):
        bonus += 0.04
    if _normalized_overlap(target_audience, record.audience):
        bonus += 0.03
    if _normalized_overlap(topic, record.topic):
        bonus += 0.03

    engagement = record.engagement
    if isinstance(engagement, (int, float)) and math.isfinite(engagement) and engagement > 0:
        # Tiny logarithmic engagement nudge capped at 0.015 so relevance stays primary
        bonus += min(0.015, 0.005 * math.log1p(float(engagement)))

    return round(candidate.similarity_score + bonus, 4)


def select_few_shot_exemplars(
    filtered_candidates: list[HydratedCandidate],
    *,
    topic: str,
    target_audience: str | None,
    tone: str | None,
    max_examples: int,
) -> list[SelectedExemplar]:
    """Select top diverse exemplars ordered cleanly by combined score."""
    if not filtered_candidates or max_examples <= 0:
        return []

    scored = [
        (
            cand,
            _compute_combined_score(
                cand,
                topic=topic,
                target_audience=target_audience,
                tone=tone,
            ),
        )
        for cand in filtered_candidates
    ]
    # Primary sort: combined_score desc, tie-break by raw similarity_score desc
    scored.sort(key=lambda pair: (pair[1], pair[0].similarity_score), reverse=True)

    chosen: list[tuple[HydratedCandidate, float]] = []
    seen_topic_buckets: set[str] = set()
    deferred: list[tuple[HydratedCandidate, float]] = []

    # First pass favors topic diversity across examples when enough candidates exist
    for cand, combined in scored:
        topic_bucket = (cand.record.topic or "").strip().lower()
        if topic_bucket and topic_bucket in seen_topic_buckets and len(scored) > max_examples:
            deferred.append((cand, combined))
            continue
        if topic_bucket:
            seen_topic_buckets.add(topic_bucket)
        chosen.append((cand, combined))
        if len(chosen) >= max_examples:
            break

    if len(chosen) < max_examples:
        for pair in deferred:
            if len(chosen) >= max_examples:
                break
            chosen.append(pair)

    return [
        SelectedExemplar(
            candidate=cand,
            rank_position=idx,
            similarity_score=round(cand.similarity_score, 4),
            combined_score=combined,
        )
        for idx, (cand, combined) in enumerate(chosen, start=1)
    ]
