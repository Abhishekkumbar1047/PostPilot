"""Pydantic v2 schemas for Stage 8 semantic indexing, FAISS retrieval, and RAG provenance."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

DatasetIndexStatus = Literal["not_indexed", "indexing", "indexed", "failed"]


class DatasetIndexResponse(BaseModel):
    """Per-dataset FAISS index state and diagnostic statistics."""

    dataset_id: uuid.UUID
    status: DatasetIndexStatus | str
    embedding_model: str
    embedding_dimension: int
    vector_count: int = 0
    indexed_records: int = 0
    skipped_records: int = 0
    similarity_metric: str = "cosine"
    index_type: str = "IndexFlatIP"
    last_indexed_at: datetime | None = None
    last_error: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class DatasetIndexDeleteResponse(BaseModel):
    """Response returned when removing a dataset's FAISS index."""

    dataset_id: uuid.UUID
    deleted: bool
    detail: str


class RAGRetrieveRequest(BaseModel):
    """Validated query payload for `POST /api/v1/rag/retrieve`."""

    topic: str = Field(min_length=2, max_length=300)
    description: str | None = Field(default=None, max_length=2000)
    target_audience: str = Field(
        default="Business Professionals", min_length=2, max_length=150
    )
    tone: str | None = Field(default=None, max_length=64)
    post_format: str | None = Field(default=None, max_length=64)
    keywords: list[str] = Field(default_factory=list, max_length=10)
    dataset_ids: list[uuid.UUID] | None = None
    top_k: int | None = Field(default=None, ge=1, le=20)
    similarity_threshold: float | None = Field(default=None, ge=-1.0, le=1.0)
    max_examples: int | None = Field(default=None, ge=1, le=10)

    @field_validator("topic", "target_audience")
    @classmethod
    def ensure_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("description", "tone", "post_format")
    @classmethod
    def normalize_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("keywords")
    @classmethod
    def normalize_keywords(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in values:
            item = raw.strip()[:60]
            lowered = item.lower()
            if item and lowered not in seen:
                seen.add(lowered)
                cleaned.append(item)
        return cleaned


class RetrievedExampleProvenance(BaseModel):
    """Provenance record for a retrieved dataset exemplar used in RAG generation or preview."""

    record_id: uuid.UUID
    dataset_id: uuid.UUID
    dataset_name: str
    source_row_number: int
    rank_position: int
    similarity_score: float
    combined_score: float
    topic: str | None = None
    tone: str | None = None
    audience: str | None = None
    hashtags: list[str] = Field(default_factory=list)
    engagement: float | None = None
    excerpt: str
    content: str | None = None


class RetrievalSummaryResponse(BaseModel):
    """Structured telemetry describing semantic search, filtering, and context assembly."""

    query_text: str
    embedding_model: str
    embedding_dimension: int
    similarity_metric: str = "cosine"
    similarity_threshold: float
    top_k: int
    searched_dataset_ids: list[uuid.UUID]
    candidate_count: int
    filtered_count: int
    selected_count: int
    context_char_count: int
    retrieval_latency_ms: int
    status: Literal["success", "no_relevant_examples"]


class RAGRetrieveResponse(BaseModel):
    """Full Stage 8 retrieval preview response including selected exemplars."""

    summary: RetrievalSummaryResponse
    examples: list[RetrievedExampleProvenance]
    context_preview: str | None = None
