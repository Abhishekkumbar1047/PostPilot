"""Genuine statistical metadata generator computed strictly from processed records."""

from __future__ import annotations

from collections import Counter
from typing import Any

from app.services.datasets.base import DuplicateGroupInfo, NormalizedRecord, RowIssue


def _build_distribution(values: list[str | None]) -> dict[str, int] | None:
    non_null = [v for v in values if v]
    if not non_null:
        return None
    counts = Counter(non_null)
    return dict(counts.most_common(20))


def _numeric_stats(values: list[float | int | None]) -> dict[str, float | int] | None:
    nums = [float(v) for v in values if v is not None]
    if not nums:
        return None
    return {
        "count": len(nums),
        "min": round(min(nums), 4),
        "max": round(max(nums), 4),
        "avg": round(sum(nums) / len(nums), 4),
    }


def generate_dataset_metadata(
    *,
    available_columns: list[str],
    normalized_columns: set[str],
    cleaning_ops_counts: dict[str, int],
    accepted_records: list[NormalizedRecord],
    duplicate_groups: list[DuplicateGroupInfo],
    issues: list[RowIssue],
    total_records: int,
    valid_records: int,
    invalid_records: int,
    duplicate_records: int,
    duration_ms: int,
    processed_at_iso: str,
) -> dict[str, Any]:
    """Build non-fabricated summary statistics and bounded validation details."""
    topic_dist = _build_distribution([r.topic for r in accepted_records])
    tone_dist = _build_distribution([r.tone for r in accepted_records])
    audience_dist = _build_distribution([r.audience for r in accepted_records])

    valid_dates = [r.record_created_at for r in accepted_records if r.record_created_at is not None]
    date_range = (
        {
            "min": min(valid_dates).isoformat(),
            "max": max(valid_dates).isoformat(),
        }
        if valid_dates
        else None
    )

    engagement_breakdown: dict[str, dict[str, float | int]] = {}
    for metric_name, vals in (
        ("engagement", [r.engagement for r in accepted_records]),
        ("likes", [r.likes for r in accepted_records]),
        ("comments", [r.comments for r in accepted_records]),
        ("shares", [r.shares for r in accepted_records]),
    ):
        stats = _numeric_stats(vals)
        if stats is not None:
            engagement_breakdown[metric_name] = stats

    warning_count = sum(1 for item in issues if item.level == "warning")
    error_count = sum(1 for item in issues if item.level == "error")
    missing_optional_fields = sum(r.missing_optional_count for r in accepted_records)

    return {
        "processed_at": processed_at_iso,
        "processing_duration_ms": duration_ms,
        "available_columns": available_columns,
        "normalized_columns": sorted(normalized_columns),
        "cleaning_operations": cleaning_ops_counts,
        "missing_optional_fields": missing_optional_fields,
        "topic_distribution": topic_dist,
        "tone_distribution": tone_dist,
        "audience_distribution": audience_dist,
        "date_range": date_range,
        "engagement_statistics": engagement_breakdown or None,
        "summary": {
            "total_rows": total_records,
            "valid_rows": valid_records,
            "accepted_rows": len(accepted_records),
            "rejected_rows": invalid_records,
            "duplicate_rows": duplicate_records,
            "warning_count": warning_count,
            "error_count": error_count,
        },
        "duplicate_groups": [grp.to_dict() for grp in duplicate_groups[:50]],
        "issues": [issue.to_dict() for issue in issues[:200]],
    }
