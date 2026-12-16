"""Shared exceptions, DTOs, and types for Stage 7 modular dataset processing."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from fastapi import status

from app.core.exceptions import AppException


class DatasetValidationError(AppException):
    """Raised when an uploaded dataset fails format, encoding, or schema validation."""

    def __init__(self, detail: str, error_code: str = "DATASET_VALIDATION_ERROR") -> None:
        super().__init__(
            detail=detail,
            error_code=error_code,
            status_code=status.HTTP_400_BAD_REQUEST,
        )


class DatasetPayloadTooLargeError(AppException):
    """Raised when upload byte size or record count exceeds configured limits."""

    def __init__(self, detail: str, error_code: str = "DATASET_TOO_LARGE") -> None:
        super().__init__(
            detail=detail,
            error_code=error_code,
            status_code=status.HTTP_413_CONTENT_TOO_LARGE
            if hasattr(status, "HTTP_413_CONTENT_TOO_LARGE")
            else 413,
        )


@dataclass(frozen=True, slots=True)
class ParsedRawRecord:
    """Single uncleaned record read from CSV or JSON with source row number."""

    source_row_number: int
    raw_fields: dict[str, Any]


@dataclass(slots=True)
class ParsedDatasetFile:
    """Parsed rows and header inventory produced by CSV/JSON processors."""

    file_format: Literal["csv", "json"]
    available_columns: list[str]
    records: list[ParsedRawRecord]
    parse_warnings: list["RowIssue"] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class RowIssue:
    """Row-level validation warning or error captured transparently during processing."""

    row_number: int
    level: Literal["warning", "error"]
    field: str
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "row_number": self.row_number,
            "level": self.level,
            "field": self.field,
            "code": self.code,
            "message": self.message,
        }


@dataclass(slots=True)
class CleanedRecord:
    """Record after whitespace/control/newline hygiene preserving original fields."""

    source_row_number: int
    original_fields: dict[str, Any]
    cleaned_fields: dict[str, Any]
    cleaning_ops: list[str]
    is_invalid_structure: bool = False


@dataclass(slots=True)
class NormalizedRecord:
    """Validated and canonicalized dataset record ready for deduplication & persistence."""

    source_row_number: int
    content: str
    original_content: str
    title: str | None
    hashtags: list[str]
    topic: str | None
    tone: str | None
    audience: str | None
    engagement: float | None
    likes: int | None
    comments: int | None
    shares: int | None
    record_created_at: datetime | None
    extra_fields: dict[str, Any]
    missing_optional_count: int
    content_hash: str = ""


@dataclass(frozen=True, slots=True)
class DuplicateGroupInfo:
    """Summary of duplicate occurrences collapsed onto a retained record."""

    content_hash: str
    retained_row_number: int
    duplicate_row_numbers: list[int]
    count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "content_hash": self.content_hash,
            "retained_row_number": self.retained_row_number,
            "duplicate_row_numbers": self.duplicate_row_numbers,
            "count": self.count,
        }


@dataclass(slots=True)
class ProcessedDatasetResult:
    """Complete result returned by the Stage 7 pipeline for persistence and reporting."""

    file_format: Literal["csv", "json"]
    status: Literal["completed", "partial_success", "failed"]
    total_records: int
    valid_records: int
    invalid_records: int
    duplicate_records: int
    processed_records: int
    accepted_records: list[NormalizedRecord]
    duplicate_groups: list[DuplicateGroupInfo]
    issues: list[RowIssue]
    metadata_json: dict[str, Any]
    duration_ms: int
