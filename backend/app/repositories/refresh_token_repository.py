"""Repository for persistent refresh-token sessions, atomic rotation, and revocation."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.refresh_token import RefreshTokenSession
from app.repositories.base import BaseRepository


class RefreshTokenRepository(BaseRepository[RefreshTokenSession]):
    """Data-access and atomic concurrency operations for `refresh_token_sessions`."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, RefreshTokenSession)

    async def get_by_jti(self, jti: str) -> RefreshTokenSession | None:
        """Fetch a refresh-token session row by its unique JWT ID (`jti`)."""
        stmt = select(RefreshTokenSession).where(RefreshTokenSession.jti == jti)
        return await self.session.scalar(stmt)

    async def rotate_atomically(
        self,
        session_id: uuid.UUID,
        *,
        now: datetime,
        replaced_by_jti: str,
    ) -> bool:
        """Atomically mark an active, unexpired refresh session as rotated.

        Returns True iff exactly one active row transitioned from unrevoked to rotated,
        preventing race conditions under concurrent refresh requests.
        """
        stmt = (
            update(RefreshTokenSession)
            .where(
                RefreshTokenSession.id == session_id,
                RefreshTokenSession.revoked_at.is_(None),
                RefreshTokenSession.expires_at > now,
            )
            .values(
                revoked_at=now,
                revoked_reason="rotated",
                replaced_by_jti=replaced_by_jti,
            )
            .execution_options(synchronize_session=False)
        )
        result = await self.session.execute(stmt)
        return (result.rowcount or 0) == 1

    async def revoke_family(
        self,
        family_id: uuid.UUID,
        *,
        reason: str,
        now: datetime,
    ) -> int:
        """Revoke all active sessions belonging to the same refresh-token family."""
        stmt = (
            update(RefreshTokenSession)
            .where(
                RefreshTokenSession.family_id == family_id,
                RefreshTokenSession.revoked_at.is_(None),
            )
            .values(revoked_at=now, revoked_reason=reason)
            .execution_options(synchronize_session=False)
        )
        result = await self.session.execute(stmt)
        return int(result.rowcount or 0)

    async def revoke_all_for_user(
        self,
        user_id: uuid.UUID,
        *,
        reason: str,
        now: datetime,
    ) -> int:
        """Revoke all active refresh-token sessions for a user."""
        stmt = (
            update(RefreshTokenSession)
            .where(
                RefreshTokenSession.user_id == user_id,
                RefreshTokenSession.revoked_at.is_(None),
            )
            .values(revoked_at=now, revoked_reason=reason)
            .execution_options(synchronize_session=False)
        )
        result = await self.session.execute(stmt)
        return int(result.rowcount or 0)
