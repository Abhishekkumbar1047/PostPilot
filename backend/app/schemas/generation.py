"""Pydantic v2 schemas for Stage 6 AI LinkedIn post generation and post editing/saving."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.rag import RetrievalSummaryResponse, RetrievedExampleProvenance

WritingTone = Literal[
    "professional",
    "conversational",
    "inspirational",
    "educational",
    "thought_leadership",
    "friendly",
    "storytelling",
    "persuasive",
]

PostFormat = Literal[
    "standard",
    "storytelling",
    "educational",
    "list_based",
    "thought_leadership",
    "problem_solution",
    "personal_experience",
    "announcement",
    # Stage 4-5 frontend compatibility aliases
    "professional",
    "promotional",
    "personal_branding",
]

ContentLength = Literal["short", "medium", "long"]
AIProviderChoice = Literal["groq", "gemini"]
GenerationModeChoice = Literal["standard", "rag_few_shot", "local_lora"]


class GeneratePostRequest(BaseModel):
    """Validated payload for `POST /api/v1/generate/single`."""

    topic: str = Field(min_length=3, max_length=300)
    description: str | None = Field(default=None, max_length=2000)
    target_audience: str = Field(
        default="Business Professionals", min_length=2, max_length=150
    )
    tone: WritingTone = "professional"
    post_format: PostFormat = "standard"
    length: ContentLength = "medium"
    keywords: list[str] = Field(default_factory=list, max_length=10)
    call_to_action: str | None = Field(default=None, max_length=300)
    provider: AIProviderChoice | None = None
    include_hashtags: bool = True
    include_emojis: bool = False
    generation_mode: GenerationModeChoice = "standard"
    dataset_ids: list[uuid.UUID] | None = None
    retrieval_top_k: int | None = Field(default=None, ge=1, le=20)
    similarity_threshold: float | None = Field(default=None, ge=-1.0, le=1.0)
    adapter_id: uuid.UUID | None = None

    @field_validator("topic", "target_audience")
    @classmethod
    def ensure_non_blank(cls, value: str) -> str:
        """Strip outer whitespace and reject blank-only values."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("description", "call_to_action")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        """Convert empty whitespace strings cleanly to None."""
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("keywords")
    @classmethod
    def normalize_keywords(cls, values: list[str]) -> list[str]:
        """Trim, deduplicate, and bound keyword items safely."""
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in values:
            item = raw.strip()[:60]
            lowered = item.lower()
            if item and lowered not in seen:
                seen.add(lowered)
                cleaned.append(item)
        return cleaned


class RegeneratePostRequest(BaseModel):
    """Optional override payload for `POST /api/v1/generate/{generation_id}/regenerate`."""

    provider: AIProviderChoice | None = None


class UpdateGeneratedPostRequest(BaseModel):
    """Validated payload for `PATCH /api/v1/posts/{post_id}`."""

    edited_content: str | None = Field(default=None, min_length=1, max_length=10000)
    hashtags: list[str] | None = Field(default=None, max_length=15)
    is_saved: bool | None = None
    expected_updated_at: datetime | None = None

    @field_validator("edited_content")
    @classmethod
    def strip_edited_content(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Edited content cannot be blank.")
        return cleaned


class GenerationMetadataResponse(BaseModel):
    """Safe, non-sensitive telemetry returned alongside generated posts."""

    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    prompt_template_version: str
    fallback_used: bool = False
    requested_provider: str | None = None
    generation_mode: GenerationModeChoice | str = "standard"
    rag_enabled: bool = False
    retrieval_summary: RetrievalSummaryResponse | None = None
    retrieved_examples: list[RetrievedExampleProvenance] = Field(default_factory=list)
    adapter_id: uuid.UUID | None = None
    adapter_name: str | None = None


class GeneratedPostResponse(BaseModel):
    """Standardized Stage 6 response for generate, regenerate, get, and save/edit."""

    generation_id: uuid.UUID
    post_id: uuid.UUID
    topic: str
    description: str | None = None
    target_audience: str
    tone: str
    post_format: str
    length: str
    hook: str | None = None
    content: str
    edited_content: str | None = None
    hashtags: list[str]
    call_to_action: str | None = None
    provider: str
    model: str
    character_count: int
    word_count: int
    is_saved: bool
    created_at: datetime
    updated_at: datetime
    generation_metadata: GenerationMetadataResponse


PostSortBy = Literal["newest", "oldest", "recently_updated"]


class PaginatedPostsResponse(BaseModel):
    """Paginated generated post history returned by `GET /api/v1/posts/history`."""

    items: list[GeneratedPostResponse]
    total: int
    page: int
    page_size: int
    has_next: bool
    has_prev: bool


class DeletePostResponse(BaseModel):
    """Safe soft-deletion confirmation returned by `DELETE /api/v1/posts/{post_id}`."""

    post_id: uuid.UUID
    deleted: bool
    detail: str
