"""Generic async repository base for SQLAlchemy ORM entities."""

from __future__ import annotations

import uuid
from typing import Generic, TypeVar

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """Reusable async CRUD primitives operating on a request-scoped AsyncSession."""

    def __init__(self, session: AsyncSession, model: type[ModelT]) -> None:
        self.session = session
        self.model = model

    async def get_by_id(self, entity_id: uuid.UUID) -> ModelT | None:
        """Fetch a single entity by UUID primary key."""
        return await self.session.get(self.model, entity_id)

    async def list_all(self, *, offset: int = 0, limit: int = 50) -> list[ModelT]:
        """Return paginated rows for the entity."""
        stmt = select(self.model).offset(offset).limit(limit)
        result = await self.session.scalars(stmt)
        return list(result.all())

    async def count(self) -> int:
        """Return total number of rows for the entity."""
        stmt = select(func.count()).select_from(self.model)
        total = await self.session.scalar(stmt)
        return int(total or 0)

    async def add(self, instance: ModelT) -> ModelT:
        """Stage a new entity in the current transaction and flush."""
        self.session.add(instance)
        await self.session.flush()
        return instance

    async def delete(self, instance: ModelT) -> None:
        """Mark an entity for deletion in the current transaction and flush."""
        await self.session.delete(instance)
        await self.session.flush()
