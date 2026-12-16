"""Repository layer for Stage 11 user-scoped historical workspace activity."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.activity import UserActivity
from app.repositories.base import BaseRepository


class ActivityRepository(BaseRepository[UserActivity]):
    """Persists and queries bounded non-sensitive `UserActivity` events."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, UserActivity)

    async def record_event(
        self,
        *,
        user_id: uuid.UUID,
        event_type: str,
        resource_type: str | None = None,
        resource_id: uuid.UUID | None = None,
        dedup_key: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> UserActivity | None:
        """Insert a compact activity event safely, deduplicating non-null `dedup_key` retries."""
        if dedup_key is not None:
            existing_stmt = select(UserActivity.id).where(
                UserActivity.user_id == user_id,
                UserActivity.event_type == event_type,
                UserActivity.dedup_key == dedup_key,
            )
            if (await self.session.execute(existing_stmt)).scalar_one_or_none() is not None:
                return None

        entry = UserActivity(
            user_id=user_id,
            event_type=event_type,
            resource_type=resource_type,
            resource_id=resource_id,
            dedup_key=dedup_key,
            metadata_json=metadata or {},
        )
        self.session.add(entry)
        await self.session.flush()
        return entry

    async def list_for_user(
        self,
        user_id: uuid.UUID,
        *,
        limit: int = 20,
    ) -> tuple[list[UserActivity], int]:
        """Return newest activity entries (bounded) plus total count for `user_id`."""
        bounded_limit = max(1, min(50, limit))
        total_stmt = (
            select(func.count())
            .select_from(UserActivity)
            .where(UserActivity.user_id == user_id)
        )
        total = int((await self.session.execute(total_stmt)).scalar_one())

        rows_stmt = (
            select(UserActivity)
            .where(UserActivity.user_id == user_id)
            .order_by(UserActivity.created_at.desc(), UserActivity.id.desc())
            .limit(bounded_limit)
        )
        rows = list((await self.session.execute(rows_stmt)).scalars().all())
        return rows, total
