"""Alias mapping, hashtag standardization, numeric/date validation & normalization."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from app.services.datasets.base import CleanedRecord, NormalizedRecord, RowIssue

FIELD_ALIASES: dict[str, str] = {
    # Content (required)
    "content": "content",
    "post_content": "content",
    "text": "content",
    "post": "content",
    "body": "content",
    "caption": "content",
    "message": "content",
    # Optional canonical fields
    "title": "title",
    "headline": "title",
    "subject": "title",
    "hashtags": "hashtags",
    "tags": "hashtags",
    "hash_tags": "hashtags",
    "topic": "topic",
    "topic_category": "topic",
    "category": "topic",
    "theme": "topic",
    "tone": "tone",
    "writing_tone": "tone",
    "voice": "tone",
    "audience": "audience",
    "target_audience": "audience",
    "engagement": "engagement",
    "engagement_score": "engagement",
    "engagement_rate": "engagement",
    "likes": "likes",
    "like_count": "likes",
    "reactions": "likes",
    "comments": "comments",
    "comment_count": "comments",
    "shares": "shares",
    "reposts": "shares",
    "share_count": "shares",
    "created_at": "created_at",
    "published_at": "created_at",
    "date": "created_at",
    "timestamp": "created_at",
}

CANONICAL_OPTIONAL_FIELDS: tuple[str, ...] = (
    "title",
    "hashtags",
    "topic",
    "tone",
    "audience",
    "engagement",
    "likes",
    "comments",
    "shares",
    "created_at",
)

_HASHTAG_TOKEN_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{1,49}$")
_DATE_FORMATS: tuple[str, ...] = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d-%m-%Y",
    "%Y-%m-%d %H:%M:%S",
)


def _canonical_key(raw_key: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", raw_key.strip().lower()).strip("_")
    return FIELD_ALIASES.get(slug, raw_key.strip())


def normalize_hashtags(raw_value: Any, row_number: int, issues: list[RowIssue], cleaning_ops: list[str]) -> list[str]:
    """Normalize hashtag string or array into valid `#Tag` tokens without inventing tags."""
    if raw_value is None:
        return []

    raw_items: list[str] = []
    if isinstance(raw_value, list):
        raw_items = [str(item) for item in raw_value if item is not None]
    elif isinstance(raw_value, str):
        raw_items = [part for part in re.split(r"[,;\s]+", raw_value.strip()) if part]
    else:
        issues.append(
            RowIssue(
                row_number=row_number,
                level="warning",
                field="hashtags",
                code="INVALID_HASHTAGS_TYPE",
                message="Hashtags field had an unexpected type and was ignored.",
            )
        )
        return []

    normalized: list[str] = []
    seen: set[str] = set()
    invalid_count = 0
    for token in raw_items:
        stripped = token.strip().lstrip("#")
        if not stripped or not _HASHTAG_TOKEN_RE.match(stripped):
            invalid_count += 1
            continue
        formatted = f"#{stripped}"
        lowered = formatted.lower()
        if lowered not in seen:
            seen.add(lowered)
            normalized.append(formatted)

    if invalid_count > 0:
        issues.append(
            RowIssue(
                row_number=row_number,
                level="warning",
                field="hashtags",
                code="MALFORMED_HASHTAG_DROPPED",
                message=f"Dropped {invalid_count} invalid hashtag token(s).",
            )
        )
    if normalized and "hashtags_normalized" not in cleaning_ops:
        cleaning_ops.append("hashtags_normalized")
    return normalized


def _parse_optional_int(raw_val: Any, field: str, row_number: int, issues: list[RowIssue]) -> int | None:
    if raw_val is None or isinstance(raw_val, bool):
        if isinstance(raw_val, bool):
            issues.append(
                RowIssue(
                    row_number=row_number,
                    level="warning",
                    field=field,
                    code="INVALID_NUMERIC_VALUE",
                    message=f"Boolean value ignored for numeric field '{field}'.",
                )
            )
        return None
    try:
        num = int(float(str(raw_val).replace(",", "").strip()))
        if num < 0:
            raise ValueError("negative value")
        return num
    except (ValueError, TypeError):
        issues.append(
            RowIssue(
                row_number=row_number,
                level="warning",
                field=field,
                code="INVALID_NUMERIC_VALUE",
                message=f"Invalid numeric value for '{field}'; stored as null.",
            )
        )
        return None


def _parse_optional_float(raw_val: Any, field: str, row_number: int, issues: list[RowIssue]) -> float | None:
    if raw_val is None or isinstance(raw_val, bool):
        if isinstance(raw_val, bool):
            issues.append(
                RowIssue(
                    row_number=row_number,
                    level="warning",
                    field=field,
                    code="INVALID_NUMERIC_VALUE",
                    message=f"Boolean value ignored for numeric field '{field}'.",
                )
            )
        return None
    try:
        cleaned = str(raw_val).replace(",", "").rstrip("%").strip()
        num = float(cleaned)
        if num < 0 or num != num:  # guard negative & NaN
            raise ValueError("out of range")
        return num
    except (ValueError, TypeError):
        issues.append(
            RowIssue(
                row_number=row_number,
                level="warning",
                field=field,
                code="INVALID_NUMERIC_VALUE",
                message=f"Invalid numeric value for '{field}'; stored as null.",
            )
        )
        return None


def _parse_optional_date(raw_val: Any, row_number: int, issues: list[RowIssue]) -> datetime | None:
    if raw_val is None:
        return None
    text = str(raw_val).strip()
    if not text:
        return None
    iso_candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed = datetime.fromisoformat(iso_candidate)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        pass

    for fmt in _DATE_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
            return parsed
        except ValueError:
            continue

    issues.append(
        RowIssue(
            row_number=row_number,
            level="warning",
            field="created_at",
            code="INVALID_DATE_VALUE",
            message="Unparseable created_at timestamp; stored as null.",
        )
    )
    return None


def _as_optional_str(val: Any, *, max_len: int) -> str | None:
    if val is None:
        return None
    text = str(val).strip()
    return text[:max_len] if text else None


def normalize_record(
    cleaned: CleanedRecord,
) -> tuple[NormalizedRecord | None, list[RowIssue], set[str]]:
    """Map aliases, validate required content & optional types, and report row issues."""
    issues: list[RowIssue] = []
    normalized_columns_used: set[str] = set()

    if cleaned.is_invalid_structure:
        issues.append(
            RowIssue(
                row_number=cleaned.source_row_number,
                level="error",
                field="record",
                code="INVALID_RECORD_TYPE",
                message="Dataset item is not a valid JSON object.",
            )
        )
        return None, issues, normalized_columns_used

    mapped: dict[str, Any] = {}
    original_content_candidate: str | None = None
    extra_fields: dict[str, Any] = {}

    for raw_key, cleaned_val in cleaned.cleaned_fields.items():
        target = _canonical_key(raw_key)
        if target == "content" or target in CANONICAL_OPTIONAL_FIELDS:
            normalized_columns_used.add(target)
            if target == "content" and original_content_candidate is None:
                orig_raw = cleaned.original_fields.get(raw_key)
                if orig_raw is not None:
                    original_content_candidate = str(orig_raw)
            if target not in mapped or mapped[target] is None:
                mapped[target] = cleaned_val
        else:
            if cleaned_val is not None:
                extra_fields[raw_key] = cleaned_val

    content_val = mapped.get("content")
    if not isinstance(content_val, str) or not content_val.strip():
        issues.append(
            RowIssue(
                row_number=cleaned.source_row_number,
                level="error",
                field="content",
                code="MISSING_CONTENT",
                message="Record is missing usable post content text.",
            )
        )
        return None, issues, normalized_columns_used

    hashtags = normalize_hashtags(
        mapped.get("hashtags"),
        cleaned.source_row_number,
        issues,
        cleaned.cleaning_ops,
    )
    title = _as_optional_str(mapped.get("title"), max_len=300)
    topic = _as_optional_str(mapped.get("topic"), max_len=150)
    tone = _as_optional_str(mapped.get("tone"), max_len=80)
    audience = _as_optional_str(mapped.get("audience"), max_len=150)
    engagement = _parse_optional_float(mapped.get("engagement"), "engagement", cleaned.source_row_number, issues)
    likes = _parse_optional_int(mapped.get("likes"), "likes", cleaned.source_row_number, issues)
    comments = _parse_optional_int(mapped.get("comments"), "comments", cleaned.source_row_number, issues)
    shares = _parse_optional_int(mapped.get("shares"), "shares", cleaned.source_row_number, issues)
    record_created_at = _parse_optional_date(mapped.get("created_at"), cleaned.source_row_number, issues)

    optional_present = [
        title is not None,
        len(hashtags) > 0,
        topic is not None,
        tone is not None,
        audience is not None,
        engagement is not None,
        likes is not None,
        comments is not None,
        shares is not None,
        record_created_at is not None,
    ]
    missing_optional_count = sum(1 for present in optional_present if not present)

    return (
        NormalizedRecord(
            source_row_number=cleaned.source_row_number,
            content=content_val,
            original_content=original_content_candidate if original_content_candidate is not None else content_val,
            title=title,
            hashtags=hashtags,
            topic=topic,
            tone=tone,
            audience=audience,
            engagement=engagement,
            likes=likes,
            comments=comments,
            shares=shares,
            record_created_at=record_created_at,
            extra_fields=extra_fields,
            missing_optional_count=missing_optional_count,
        ),
        issues,
        normalized_columns_used,
    )
