"""ORM model for persisted user-scoped recent workspace activity (`user_activities`)."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, JSONBCompat, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.user import User


class UserActivity(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Stores compact, non-sensitive historical user activity events (`user_activities`)."""

    __tablename__ = "user_activities"
    __table_args__ = (
        UniqueConstraint("user_id", "event_type", "dedup_key", name="uq_user_activities_dedup"),
        Index("ix_user_activities_user_created", "user_id", "created_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    resource_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True, index=True
    )
    dedup_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, nullable=False, default=dict
    )

    user: Mapped[User] = relationship(back_populates="activities")
