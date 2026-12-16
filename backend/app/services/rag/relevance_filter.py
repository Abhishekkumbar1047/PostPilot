"""Similarity threshold filtering and duplicate suppression for retrieved exemplars."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from app.models.dataset import DatasetRecord

_WHITESPACE_RE = re.compile(r"\s+")


@dataclass(slots=True)
class HydratedCandidate:
    """Candidate record retrieved from FAISS and hydrated from PostgreSQL."""

    record: DatasetRecord
    dataset_name: str
    similarity_score: float
    source_row_number: int


def filter_relevant_candidates(
    candidates: list[HydratedCandidate],
    *,
    similarity_threshold: float,
    min_content_chars: int = 12,
) -> list[HydratedCandidate]:
    """Filter candidates below similarity cutoff and suppress empty/duplicate posts."""
    ordered = sorted(candidates, key=lambda item: item.similarity_score, reverse=True)
    accepted: list[HydratedCandidate] = []
    seen_hashes: set[str] = set()
    seen_normalized_texts: set[str] = set()
    seen_record_ids: set[uuid.UUID] = set()

    for candidate in ordered:
        if candidate.similarity_score < similarity_threshold:
            continue
        if candidate.record.id in seen_record_ids:
            continue

        cleaned_text = _WHITESPACE_RE.sub(" ", (candidate.record.content or "").strip())
        if len(cleaned_text) < min_content_chars:
            continue

        content_hash = candidate.record.content_hash or ""
        norm_key = cleaned_text.lower()
        if (content_hash and content_hash in seen_hashes) or norm_key in seen_normalized_texts:
            continue

        seen_record_ids.add(candidate.record.id)
        if content_hash:
            seen_hashes.add(content_hash)
        seen_normalized_texts.add(norm_key)
        accepted.append(candidate)

    return accepted
