"""ORM model for authenticated PostPilot application users."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONBCompat, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.activity import UserActivity
    from app.models.dataset import Dataset, DatasetRecord
    from app.models.dataset_index import DatasetIndex
    from app.models.evaluation_benchmark import (
        EvaluationDataset,
        EvaluationRun,
        HumanEvaluation,
    )
    from app.models.finetuning import FineTunedAdapter, FineTuningJob
    from app.models.generation import ComparisonSession, GeneratedPost, GenerationRun
    from app.models.persona import PersonaProfile
    from app.models.refresh_token import RefreshTokenSession


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Stores authenticated user accounts (`users`)."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="user")
    preferences_json: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, nullable=False, default=dict, server_default=text("'{}'")
    )

    personas: Mapped[list[PersonaProfile]] = relationship(
        back_populates="user",
        passive_deletes=True,
    )
    comparison_sessions: Mapped[list[ComparisonSession]] = relationship(
        back_populates="user",
        passive_deletes=True,
    )
    generation_runs: Mapped[list[GenerationRun]] = relationship(
        back_populates="user",
        passive_deletes=True,
    )
    generated_posts: Mapped[list[GeneratedPost]] = relationship(
        back_populates="user",
        passive_deletes=True,
    )
    refresh_sessions: Mapped[list[RefreshTokenSession]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    datasets: Mapped[list[Dataset]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    dataset_records: Mapped[list[DatasetRecord]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    dataset_indexes: Mapped[list[DatasetIndex]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    fine_tuning_jobs: Mapped[list[FineTuningJob]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    fine_tuned_adapters: Mapped[list[FineTunedAdapter]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    evaluation_datasets: Mapped[list[EvaluationDataset]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    evaluation_runs: Mapped[list[EvaluationRun]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    human_evaluations: Mapped[list[HumanEvaluation]] = relationship(
        back_populates="reviewer",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    activities: Mapped[list[UserActivity]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
