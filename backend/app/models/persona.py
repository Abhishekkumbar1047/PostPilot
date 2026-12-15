"""ORM model for reusable author/brand persona profiles."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONBCompat, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.exemplar import ExemplarPost
    from app.models.generation import ComparisonSession, GenerationRun


class PersonaProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Stores reusable author/brand writing personas (`persona_profiles`)."""

    __tablename__ = "persona_profiles"

    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    role_title: Mapped[str] = mapped_column(String(150), nullable=False)
    industry: Mapped[str] = mapped_column(String(150), nullable=False)
    tone_tags: Mapped[list[str]] = mapped_column(JSONBCompat, nullable=False, default=list)
    hook_style: Mapped[str] = mapped_column(String(100), nullable=False)
    formatting_rules: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, nullable=False, default=dict
    )
    sample_voice_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    exemplar_posts: Mapped[list[ExemplarPost]] = relationship(
        back_populates="persona",
        passive_deletes=True,
    )
    comparison_sessions: Mapped[list[ComparisonSession]] = relationship(
        back_populates="persona",
        passive_deletes=True,
    )
    generation_runs: Mapped[list[GenerationRun]] = relationship(
        back_populates="persona",
        passive_deletes=True,
    )
