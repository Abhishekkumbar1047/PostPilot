"""ORM models for comparison sessions, generation runs, generated posts, and retrieval logs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, JSONBCompat, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.evaluation import EvaluationFeedback
    from app.models.exemplar import ExemplarPost
    from app.models.persona import PersonaProfile
    from app.models.user import User


class ComparisonSession(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Groups side-by-side generation runs triggered from the same prompt (`comparison_sessions`)."""

    __tablename__ = "comparison_sessions"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    persona_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("persona_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    topic: Mapped[str] = mapped_column(String(500), nullable=False)
    key_points: Mapped[list[str]] = mapped_column(JSONBCompat, nullable=False, default=list)
    post_format: Mapped[str] = mapped_column(String(64), nullable=False)
    target_length: Mapped[str] = mapped_column(String(32), nullable=False)
    winning_post_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "generated_posts.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_comparison_sessions_winning_post_id",
        ),
        nullable=True,
    )

    user: Mapped[User | None] = relationship(back_populates="comparison_sessions")
    persona: Mapped[PersonaProfile] = relationship(back_populates="comparison_sessions")
    generation_runs: Mapped[list[GenerationRun]] = relationship(
        back_populates="comparison_session",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    evaluation_feedbacks: Mapped[list[EvaluationFeedback]] = relationship(
        back_populates="comparison_session",
        passive_deletes=True,
    )


class GenerationRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Execution telemetry for a single model generation run (`generation_runs`)."""

    __tablename__ = "generation_runs"

    comparison_session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("comparison_sessions.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    persona_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("persona_profiles.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    strategy: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    adapter_version: Mapped[str | None] = mapped_column(String(120), nullable=True)
    prompt_template_version: Mapped[str] = mapped_column(String(64), nullable=False)
    final_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieval_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSONBCompat, nullable=True
    )

    comparison_session: Mapped[ComparisonSession | None] = relationship(
        back_populates="generation_runs"
    )
    user: Mapped[User | None] = relationship(back_populates="generation_runs")
    persona: Mapped[PersonaProfile | None] = relationship(back_populates="generation_runs")
    generated_post: Mapped[GeneratedPost | None] = relationship(
        back_populates="generation_run",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    retrieval_logs: Mapped[list[RetrievalLog]] = relationship(
        back_populates="generation_run",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class GeneratedPost(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Generated LinkedIn post content and structural metrics (`generated_posts`)."""

    __tablename__ = "generated_posts"

    generation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("generation_runs.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    topic: Mapped[str | None] = mapped_column(String(500), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_audience: Mapped[str | None] = mapped_column(String(150), nullable=True)
    writing_tone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    post_format: Mapped[str | None] = mapped_column(String(64), nullable=True)
    content_length: Mapped[str | None] = mapped_column(String(32), nullable=True)
    hook: Mapped[str | None] = mapped_column(Text, nullable=True)
    call_to_action: Mapped[str | None] = mapped_column(String(300), nullable=True)
    hashtags: Mapped[list[str] | None] = mapped_column(JSONBCompat, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    edited_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)
    has_hook: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_cta: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    hashtag_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    readability_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_saved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )

    generation_run: Mapped[GenerationRun] = relationship(back_populates="generated_post")
    user: Mapped[User | None] = relationship(back_populates="generated_posts")
    evaluation_feedbacks: Mapped[list[EvaluationFeedback]] = relationship(
        back_populates="generated_post",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class RetrievalLog(UUIDPrimaryKeyMixin, Base):
    """Audit trail linking RAG generation runs to retrieved FAISS exemplars (`retrieval_logs`)."""

    __tablename__ = "retrieval_logs"
    __table_args__ = (
        UniqueConstraint("generation_run_id", "rank_position", name="uq_retrieval_run_rank"),
    )

    generation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("generation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    exemplar_post_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("exemplar_posts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rank_position: Mapped[int] = mapped_column(Integer, nullable=False)
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False)

    generation_run: Mapped[GenerationRun] = relationship(back_populates="retrieval_logs")
    exemplar_post: Mapped[ExemplarPost] = relationship(back_populates="retrieval_logs")
