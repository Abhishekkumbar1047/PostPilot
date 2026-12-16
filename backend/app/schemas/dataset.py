"""Pydantic v2 schemas for Stage 7 dataset processing reports, listings, and records."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class DatasetRowIssueSchema(BaseModel):
    """Transparent row-level validation warning or error."""

    row_number: int
    level: Literal["warning", "error"]
    field: str
    code: str
    message: str


class DatasetDuplicateGroupSchema(BaseModel):
    """Summary of duplicates collapsed onto a retained row."""

    content_hash: str
    retained_row_number: int
    duplicate_row_numbers: list[int]
    count: int


class DatasetSummaryResponse(BaseModel):
    """Dataset overview and processing summary returned in lists and detail views."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    original_filename: str
    file_format: Literal["csv", "json"] | str
    file_size: int
    status: str
    total_records: int
    valid_records: int
    invalid_records: int
    duplicate_records: int
    processed_records: int
    batch_size: int
    processing_duration_ms: int
    can_reprocess: bool
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class DatasetListResponse(BaseModel):
    """Paginated list of authenticated user's datasets."""

    items: list[DatasetSummaryResponse]
    total: int
    page: int
    page_size: int


class DatasetRecordResponse(BaseModel):
    """Normalized record belonging to a processed dataset."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dataset_id: uuid.UUID
    content: str
    original_content: str
    content_hash: str
    title: str | None = None
    hashtags: list[str]
    topic: str | None = None
    tone: str | None = None
    audience: str | None = None
    engagement: float | None = None
    likes: int | None = None
    comments: int | None = None
    shares: int | None = None
    record_created_at: datetime | None = None
    source_row_number: int
    extra_fields: dict[str, Any]
    created_at: datetime


class DatasetRecordsListResponse(BaseModel):
    """Paginated normalized records owned by the authenticated caller."""

    dataset_id: uuid.UUID
    items: list[DatasetRecordResponse]
    total: int
    page: int
    page_size: int


class DatasetDeleteResponse(BaseModel):
    """Confirmation payload after deleting a dataset and associated records."""

    detail: str
