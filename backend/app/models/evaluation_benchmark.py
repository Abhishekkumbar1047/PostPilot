"""ORM models for Stage 10 evaluation datasets, examples, runs, results & human reviews."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, JSONBCompat, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.dataset import Dataset
    from app.models.generation import GenerationRun
    from app.models.user import User


class EvaluationDataset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Stores curated or imported user-owned evaluation suites (`evaluation_datasets`)."""

    __tablename__ = "evaluation_datasets"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_dataset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("datasets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")
    split_seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    split_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_examples: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    eligible_examples: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    excluded_examples: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates_removed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reference_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, nullable=False, default=dict
    )

    user: Mapped[User] = relationship(back_populates="evaluation_datasets")
    source_dataset: Mapped[Dataset | None] = relationship()
    examples: Mapped[list[EvaluationExample]] = relationship(
        back_populates="evaluation_dataset",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    runs: Mapped[list[EvaluationRun]] = relationship(
        back_populates="evaluation_dataset",
        passive_deletes=True,
    )


class EvaluationExample(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Single evaluation prompt with optional reference answer and provenance (`evaluation_examples`)."""

    __tablename__ = "evaluation_examples"

    evaluation_dataset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evaluation_datasets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_dataset_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    source_row_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prompt_text: Mapped[str] = mapped_column(Text, nullable=False)
    topic: Mapped[str] = mapped_column(String(300), nullable=False)
    target_audience: Mapped[str] = mapped_column(
        String(150), nullable=False, default="Business Professionals"
    )
    writing_tone: Mapped[str] = mapped_column(String(64), nullable=False, default="professional")
    post_format: Mapped[str] = mapped_column(String(64), nullable=False, default="standard")
    content_length: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    keywords: Mapped[list[str]] = mapped_column(JSONBCompat, nullable=False, default=list)
    reference_post: Mapped[str | None] = mapped_column(Text, nullable=True)
    reference_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, nullable=False, default=dict
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    exclusion_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    evaluation_dataset: Mapped[EvaluationDataset] = relationship(back_populates="examples")


class EvaluationRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Structured multi-arm evaluation run & configuration provenance (`evaluation_runs`)."""

    __tablename__ = "evaluation_runs"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evaluation_dataset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evaluation_datasets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    run_name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    selected_methods: Mapped[list[str]] = mapped_column(
        JSONBCompat, nullable=False, default=list
    )
    selected_metrics: Mapped[list[str]] = mapped_column(
        JSONBCompat, nullable=False, default=list
    )
    config_json: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, nullable=False, default=dict
    )
    examples_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    examples_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    examples_succeeded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    examples_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    metrics_summary: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, nullable=False, default=dict
    )
    provenance_json: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, nullable=False, default=dict
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="evaluation_runs")
    evaluation_dataset: Mapped[EvaluationDataset | None] = relationship(back_populates="runs")
    results: Mapped[list[EvaluationResult]] = relationship(
        back_populates="evaluation_run",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    human_reviews: Mapped[list[HumanEvaluation]] = relationship(
        back_populates="evaluation_run",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class EvaluationResult(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Per-example, per-method evaluated generation output & metric breakdown (`evaluation_results`)."""

    __tablename__ = "evaluation_results"

    evaluation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evaluation_example_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evaluation_examples.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    generation_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("generation_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    method: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    adapter_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    generated_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    hashtags: Mapped[list[str]] = mapped_column(JSONBCompat, nullable=False, default=list)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, nullable=False, default=dict
    )
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retrieval_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    evaluation_run: Mapped[EvaluationRun] = relationship(back_populates="results")
    evaluation_example: Mapped[EvaluationExample | None] = relationship()
    generation_run: Mapped[GenerationRun | None] = relationship()
    reviews: Mapped[list[HumanEvaluation]] = relationship(
        back_populates="evaluation_result",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class HumanEvaluation(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Explicit 1-5 human review scores & notes tied to an authenticated reviewer (`human_evaluations`)."""

    __tablename__ = "human_evaluations"
    __table_args__ = (
        CheckConstraint("relevance BETWEEN 1 AND 5", name="human_eval_relevance_range"),
        CheckConstraint("readability BETWEEN 1 AND 5", name="human_eval_readability_range"),
        CheckConstraint(
            "professional_tone BETWEEN 1 AND 5", name="human_eval_professional_tone_range"
        ),
        CheckConstraint(
            "engagement_potential BETWEEN 1 AND 5",
            name="human_eval_engagement_potential_range",
        ),
        CheckConstraint("originality BETWEEN 1 AND 5", name="human_eval_originality_range"),
        CheckConstraint(
            "overall_quality BETWEEN 1 AND 5", name="human_eval_overall_quality_range"
        ),
    )

    evaluation_result_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evaluation_results.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evaluation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reviewer_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    relevance: Mapped[int] = mapped_column(Integer, nullable=False)
    readability: Mapped[int] = mapped_column(Integer, nullable=False)
    professional_tone: Mapped[int] = mapped_column(Integer, nullable=False)
    engagement_potential: Mapped[int] = mapped_column(Integer, nullable=False)
    originality: Mapped[int] = mapped_column(Integer, nullable=False)
    overall_quality: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    evaluation_result: Mapped[EvaluationResult] = relationship(back_populates="reviews")
    evaluation_run: Mapped[EvaluationRun] = relationship(back_populates="human_reviews")
    reviewer: Mapped[User] = relationship(back_populates="human_evaluations")
