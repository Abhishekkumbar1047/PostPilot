"""Pydantic v2 schemas for Stage 10 evaluation datasets, capabilities, runs, results & reviews."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

EvaluationMethod = Literal["standard_llm", "rag_few_shot", "local_lora"]
EvaluationMetricName = Literal[
    "bleu",
    "rouge",
    "bert_score",
    "semantic_similarity",
    "relevance",
    "readability",
    "diversity",
    "performance",
]
EvaluationRunStatus = Literal[
    "queued",
    "running",
    "completed",
    "partially_completed",
    "failed",
    "cancelled",
]


class MethodCapabilityStatus(BaseModel):
    method: EvaluationMethod
    label: str
    available: bool
    status: Literal["available", "unavailable", "not_configured"]
    reason: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class MetricCapabilityStatus(BaseModel):
    metric: EvaluationMetricName
    label: str
    available: bool
    requires_reference: bool
    status: Literal["available", "unavailable"]
    reason: str | None = None
    method_label: str
    limitation: str


class EvaluationCapabilitiesResponse(BaseModel):
    methods: list[MethodCapabilityStatus]
    metrics: list[MetricCapabilityStatus]
    max_examples_per_run: int
    auto_model_download_enabled: bool
    cost_estimation_enabled: bool


class CreateEvaluationExampleItem(BaseModel):
    prompt_text: str = Field(min_length=3, max_length=3000)
    topic: str | None = Field(default=None, max_length=300)
    target_audience: str = Field(default="Business Professionals", min_length=2, max_length=150)
    writing_tone: str = Field(default="professional", min_length=2, max_length=64)
    post_format: str = Field(default="standard", min_length=2, max_length=64)
    content_length: Literal["short", "medium", "long"] = "medium"
    language: str = Field(default="en", min_length=2, max_length=16)
    keywords: list[str] = Field(default_factory=list, max_length=10)
    reference_post: str | None = Field(default=None, max_length=10000)
    reference_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("prompt_text")
    @classmethod
    def normalize_prompt(cls, value: str) -> str:
        return value.strip()

    @field_validator("reference_post")
    @classmethod
    def clean_reference(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class CreateEvaluationDatasetRequest(BaseModel):
    """Create either a manual evaluation dataset or a curated split from a Stage 7 dataset."""

    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    source_dataset_id: uuid.UUID | None = None
    examples: list[CreateEvaluationExampleItem] = Field(default_factory=list, max_length=500)
    treat_stage7_content_as_reference: bool = False
    split_seed: int | None = Field(default=42, ge=0, le=2_147_483_647)
    split_ratio: float | None = Field(default=None, ge=0.05, le=0.5)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("name must contain at least 2 non-whitespace characters.")
        return cleaned


class AddEvaluationExamplesRequest(BaseModel):
    examples: list[CreateEvaluationExampleItem] = Field(min_length=1, max_length=200)


class EvaluationExampleResponse(BaseModel):
    id: uuid.UUID
    evaluation_dataset_id: uuid.UUID
    source_dataset_id: uuid.UUID | None = None
    source_record_id: uuid.UUID | None = None
    source_row_number: int | None = None
    prompt_text: str
    topic: str
    target_audience: str
    writing_tone: str
    post_format: str
    content_length: str
    language: str
    keywords: list[str]
    reference_post: str | None = None
    has_reference: bool
    reference_metadata: dict[str, Any]
    eligible: bool
    exclusion_reason: str | None = None
    created_at: datetime


class EvaluationDatasetResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    source_dataset_id: uuid.UUID | None = None
    name: str
    description: str | None = None
    source_type: str
    split_seed: int | None = None
    split_ratio: float | None = None
    total_examples: int
    eligible_examples: int
    excluded_examples: int
    duplicates_removed: int
    reference_count: int
    has_references: bool
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class EvaluationDatasetDetailResponse(BaseModel):
    dataset: EvaluationDatasetResponse
    examples: list[EvaluationExampleResponse]


class EvaluationDatasetDeleteResponse(BaseModel):
    dataset_id: uuid.UUID
    deleted: bool
    detail: str


class EvaluationConfigValidateRequest(BaseModel):
    evaluation_dataset_id: uuid.UUID
    methods: list[EvaluationMethod] = Field(min_length=1, max_length=3)
    metrics: list[EvaluationMetricName] = Field(min_length=1, max_length=8)
    provider: Literal["groq", "gemini"] | None = None
    rag_dataset_ids: list[uuid.UUID] | None = None
    rag_top_k: int | None = Field(default=None, ge=1, le=20)
    rag_similarity_threshold: float | None = Field(default=None, ge=-1.0, le=1.0)
    adapter_id: uuid.UUID | None = None
    sample_limit: int = Field(default=10, ge=1, le=100)


class EvaluationConfigValidationResponse(BaseModel):
    valid: bool
    runnable_methods: list[EvaluationMethod]
    blocked_methods: dict[str, str]
    available_metrics: list[EvaluationMetricName]
    unavailable_metrics: dict[str, str]
    warnings: list[str]
    errors: list[str]


class CreateEvaluationRunRequest(BaseModel):
    run_name: str = Field(min_length=3, max_length=200)
    evaluation_dataset_id: uuid.UUID
    methods: list[EvaluationMethod] = Field(min_length=1, max_length=3)
    metrics: list[EvaluationMetricName] = Field(min_length=1, max_length=8)
    provider: Literal["groq", "gemini"] | None = None
    rag_dataset_ids: list[uuid.UUID] | None = None
    rag_top_k: int | None = Field(default=None, ge=1, le=20)
    rag_similarity_threshold: float | None = Field(default=None, ge=-1.0, le=1.0)
    adapter_id: uuid.UUID | None = None
    sample_limit: int = Field(default=10, ge=1, le=100)

    @field_validator("run_name")
    @classmethod
    def clean_run_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("run_name must have at least 3 characters.")
        return cleaned


class EvaluationRunResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    evaluation_dataset_id: uuid.UUID | None = None
    run_name: str
    status: EvaluationRunStatus | str
    selected_methods: list[str]
    selected_metrics: list[str]
    config: dict[str, Any]
    examples_total: int
    examples_processed: int
    examples_succeeded: int
    examples_failed: int
    metrics_summary: dict[str, Any]
    provenance: dict[str, Any]
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class EvaluationResultResponse(BaseModel):
    id: uuid.UUID
    evaluation_run_id: uuid.UUID
    evaluation_example_id: uuid.UUID | None = None
    generation_run_id: uuid.UUID | None = None
    method: str
    provider: str | None = None
    model_name: str | None = None
    adapter_id: uuid.UUID | None = None
    status: str
    generated_content: str | None = None
    hashtags: list[str]
    metrics: dict[str, Any]
    latency_ms: int | None = None
    retrieval_latency_ms: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    estimated_cost_usd: float | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime


class EvaluationRunResultsResponse(BaseModel):
    run: EvaluationRunResponse
    results: list[EvaluationResultResponse]


class CompareEvaluationRequest(BaseModel):
    run_id: uuid.UUID
    methods: list[EvaluationMethod] | None = None


class MethodComparisonSummary(BaseModel):
    method: str
    completed_count: int
    failed_count: int
    unavailable_count: int
    providers: list[str]
    models: list[str]
    avg_latency_ms: float | None = None
    total_tokens: int | None = None
    estimated_cost_usd: float | None = None
    metric_averages: dict[str, float | None]
    metric_sample_counts: dict[str, int]
    unavailable_metrics: dict[str, str]
    human_review_count: int = 0
    human_review_averages: dict[str, float] = Field(default_factory=dict)


class AlignedExampleComparison(BaseModel):
    evaluation_example_id: uuid.UUID | None = None
    prompt_text: str | None = None
    topic: str | None = None
    reference_post: str | None = None
    outputs_by_method: dict[str, EvaluationResultResponse]


class CompareEvaluationResponse(BaseModel):
    run_id: uuid.UUID
    run_name: str
    run_status: str
    comparable: bool
    comparability_notes: list[str]
    winner_declaration: str | None = None
    method_summaries: list[MethodComparisonSummary]
    aligned_examples: list[AlignedExampleComparison]


class CreateHumanReviewRequest(BaseModel):
    relevance: int = Field(ge=1, le=5)
    readability: int = Field(ge=1, le=5)
    professional_tone: int = Field(ge=1, le=5)
    engagement_potential: int = Field(ge=1, le=5)
    originality: int = Field(ge=1, le=5)
    overall_quality: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)

    @field_validator("comment")
    @classmethod
    def clean_comment(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class HumanReviewResponse(BaseModel):
    id: uuid.UUID
    evaluation_result_id: uuid.UUID
    evaluation_run_id: uuid.UUID
    reviewer_user_id: uuid.UUID
    relevance: int
    readability: int
    professional_tone: int
    engagement_potential: int
    originality: int
    overall_quality: int
    comment: str | None = None
    created_at: datetime


class ResultReviewsResponse(BaseModel):
    evaluation_result_id: uuid.UUID
    count: int
    dimension_averages: dict[str, float]
    reviews: list[HumanReviewResponse]
