"""Safe, deduplicated user activity recording helper (`user_activities`)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.activity_repository import ActivityRepository

_ALLOWED_META_KEYS = frozenset(
    {
        "topic",
        "provider",
        "generation_mode",
        "post_format",
        "dataset_name",
        "run_name",
        "status",
        "method",
        "fields_updated",
    }
)


def _sanitize_metadata(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return {}
    cleaned: dict[str, Any] = {}
    for key, val in raw.items():
        if key not in _ALLOWED_META_KEYS or val is None:
            continue
        if isinstance(val, str):
            text = val.strip()[:120]
            if text:
                cleaned[key] = text
        elif isinstance(val, (int, float, bool)):
            cleaned[key] = val
        elif isinstance(val, list):
            cleaned[key] = [str(item)[:60] for item in val[:10]]
    return cleaned


class ActivityService:
    """Records safe, bounded workspace events for the authenticated user."""

    def __init__(self, session: AsyncSession) -> None:
        self.repo = ActivityRepository(session)

    async def record(
        self,
        *,
        user_id: uuid.UUID,
        event_type: str,
        resource_type: str | None = None,
        resource_id: uuid.UUID | None = None,
        dedup_key: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Persist a compact activity row inside the caller's transaction."""
        await self.repo.record_event(
            user_id=user_id,
            event_type=event_type,
            resource_type=resource_type,
            resource_id=resource_id,
            dedup_key=dedup_key,
            metadata=_sanitize_metadata(metadata),
        )
