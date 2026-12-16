"""Repository operations for Stage 9 FineTuningJob and FineTunedAdapter persistence."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finetuning import FineTunedAdapter, FineTuningJob
from app.repositories.base import BaseRepository


class FineTuningJobRepository(BaseRepository[FineTuningJob]):
    """Data-access layer for user-owned FineTuningJob records."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, FineTuningJob)

    async def list_for_user(self, user_id: uuid.UUID) -> list[FineTuningJob]:
        stmt = (
            select(FineTuningJob)
            .where(FineTuningJob.user_id == user_id)
            .order_by(FineTuningJob.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())


class FineTunedAdapterRepository(BaseRepository[FineTunedAdapter]):
    """Data-access layer for user-owned FineTunedAdapter records."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, FineTunedAdapter)

    async def list_for_user(
        self, user_id: uuid.UUID, *, status_filter: str | None = None
    ) -> list[FineTunedAdapter]:
        filters = [FineTunedAdapter.user_id == user_id]
        if status_filter is not None:
            filters.append(FineTunedAdapter.status == status_filter)
        stmt = (
            select(FineTunedAdapter)
            .where(*filters)
            .order_by(FineTunedAdapter.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
