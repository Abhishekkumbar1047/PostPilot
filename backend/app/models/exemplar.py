"""ORM model for curated exemplar posts indexed in FAISS."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, JSONBCompat, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.generation import RetrievalLog
    from app.models.persona import PersonaProfile


class ExemplarPost(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Stores curated public/synthetic exemplar posts (`exemplar_posts`)."""

    __tablename__ = "exemplar_posts"

    persona_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("persona_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    dataset_name: Mapped[str] = mapped_column(String(120), nullable=False)
    post_format: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    topic_category: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)
    faiss_vector_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, nullable=False, default=dict
    )

    persona: Mapped[PersonaProfile | None] = relationship(back_populates="exemplar_posts")
    retrieval_logs: Mapped[list[RetrievalLog]] = relationship(
        back_populates="exemplar_post",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
