"""ORM model for human evaluation ratings and comparison preference votes."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.generation import ComparisonSession, GeneratedPost


class EvaluationFeedback(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Stores human 1-5 ratings and winner votes (`evaluation_feedback`)."""

    __tablename__ = "evaluation_feedback"
    __table_args__ = (
        CheckConstraint("overall_rating BETWEEN 1 AND 5", name="overall_rating_range"),
        CheckConstraint("hook_quality BETWEEN 1 AND 5", name="hook_quality_range"),
        CheckConstraint("tone_alignment BETWEEN 1 AND 5", name="tone_alignment_range"),
        CheckConstraint("naturalness BETWEEN 1 AND 5", name="naturalness_range"),
    )

    generated_post_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("generated_posts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    comparison_session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("comparison_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    overall_rating: Mapped[int] = mapped_column(Integer, nullable=False)
    hook_quality: Mapped[int] = mapped_column(Integer, nullable=False)
    tone_alignment: Mapped[int] = mapped_column(Integer, nullable=False)
    naturalness: Mapped[int] = mapped_column(Integer, nullable=False)
    is_preferred_winner: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)

    generated_post: Mapped[GeneratedPost] = relationship(back_populates="evaluation_feedbacks")
    comparison_session: Mapped[ComparisonSession | None] = relationship(
        back_populates="evaluation_feedbacks"
    )
