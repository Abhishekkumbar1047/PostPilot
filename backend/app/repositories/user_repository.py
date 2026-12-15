"""User repository for email lookup and account persistence."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    """Data-access helpers for `users` table."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, User)

    async def get_by_email(self, email: str) -> User | None:
        """Fetch a user by normalized lowercase email address."""
        normalized = email.strip().lower()
        stmt = select(User).where(func.lower(User.email) == normalized)
        return await self.session.scalar(stmt)

    async def exists_by_email(self, email: str) -> bool:
        """Return True when a user with the given email already exists."""
        return (await self.get_by_email(email)) is not None
