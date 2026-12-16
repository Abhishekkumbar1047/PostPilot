"""ORM models for Stage 7 user-uploaded datasets (`datasets`) and processed rows (`dataset_records`)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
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
    from app.models.dataset_index import DatasetIndex
    from app.models.user import User


class Dataset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents a user-uploaded CSV or JSON dataset and its processing report (`datasets`)."""

    __tablename__ = "datasets"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    total_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    invalid_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    batch_size: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    processing_duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, nullable=False, default=dict
    )

    user: Mapped[User] = relationship(back_populates="datasets")
    records: Mapped[list[DatasetRecord]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    rag_index: Mapped[DatasetIndex | None] = relationship(
        back_populates="dataset",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class DatasetRecord(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Represents a cleaned, deduplicated, normalized record belonging to a Dataset."""

    __tablename__ = "dataset_records"
    __table_args__ = (
        UniqueConstraint("dataset_id", "content_hash", name="uq_dataset_records_dataset_hash"),
        UniqueConstraint(
            "dataset_id", "source_row_number", name="uq_dataset_records_dataset_row"
        ),
    )

    dataset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("datasets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    original_content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str | None] = mapped_column(String(300), nullable=True)
    hashtags: Mapped[list[str]] = mapped_column(JSONBCompat, nullable=False, default=list)
    topic: Mapped[str | None] = mapped_column(String(150), nullable=True, index=True)
    tone: Mapped[str | None] = mapped_column(String(80), nullable=True)
    audience: Mapped[str | None] = mapped_column(String(150), nullable=True)
    engagement: Mapped[float | None] = mapped_column(Float, nullable=True)
    likes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comments: Mapped[int | None] = mapped_column(Integer, nullable=True)
    shares: Mapped[int | None] = mapped_column(Integer, nullable=True)
    record_created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    extra_fields: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, nullable=False, default=dict
    )

    dataset: Mapped[Dataset] = relationship(back_populates="records")
    user: Mapped[User] = relationship(back_populates="dataset_records")
