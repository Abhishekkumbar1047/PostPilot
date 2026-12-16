"""Deterministic exact & whitespace/case-normalized duplicate detection."""

from __future__ import annotations

import hashlib
import re

from app.services.datasets.base import (
    DatasetValidationError,
    DuplicateGroupInfo,
    NormalizedRecord,
    RowIssue,
)

_NORMALIZE_WS_RE = re.compile(r"\s+")


def compute_content_hash(content: str) -> str:
    """Compute deterministic SHA-256 hash using whitespace- and case-normalized text."""
    comparison_key = _NORMALIZE_WS_RE.sub(" ", content).strip().lower()
    return hashlib.sha256(comparison_key.encode("utf-8")).hexdigest()


def deduplicate_records(
    records: list[NormalizedRecord],
    *,
    strategy: str = "keep_first",
) -> tuple[list[NormalizedRecord], list[DuplicateGroupInfo], list[RowIssue]]:
    """Detect exact and normalized duplicates without stripping emojis/punctuation from content."""
    retained: list[NormalizedRecord] = []
    first_seen_by_hash: dict[str, NormalizedRecord] = {}
    dup_rows_by_hash: dict[str, list[int]] = {}
    issues: list[RowIssue] = []

    for rec in records:
        content_hash = compute_content_hash(rec.content)
        rec.content_hash = content_hash

        if content_hash not in first_seen_by_hash:
            first_seen_by_hash[content_hash] = rec
            retained.append(rec)
            continue

        if strategy == "error":
            raise DatasetValidationError(
                f"Duplicate post content detected at row {rec.source_row_number}.",
                error_code="DUPLICATE_DATASET_RECORD",
            )

        keeper = first_seen_by_hash[content_hash]
        dup_rows_by_hash.setdefault(content_hash, []).append(rec.source_row_number)
        issues.append(
            RowIssue(
                row_number=rec.source_row_number,
                level="warning",
                field="content",
                code="DUPLICATE_RECORD_SKIPPED",
                message=(
                    f"Duplicate of row {keeper.source_row_number}; "
                    "skipped duplicate occurrence."
                ),
            )
        )

    groups = [
        DuplicateGroupInfo(
            content_hash=content_hash,
            retained_row_number=first_seen_by_hash[content_hash].source_row_number,
            duplicate_row_numbers=dup_rows,
            count=len(dup_rows),
        )
        for content_hash, dup_rows in dup_rows_by_hash.items()
    ]
    return retained, groups, issues
