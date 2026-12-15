"""Shared FastAPI dependencies injected across API endpoints."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import ServiceUnavailableError
from app.db.session import DatabaseManager


def get_app_settings(request: Request) -> Settings:
    """Provide application settings from app state or cached fallback."""
    state_settings = getattr(request.app.state, "settings", None)
    if isinstance(state_settings, Settings):
        return state_settings
    return get_settings()


def get_request_id(request: Request) -> str:
    """Return the correlation request ID assigned by `RequestContextMiddleware`."""
    return getattr(request.state, "request_id", "-")


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    """Provide a request-scoped async SQLAlchemy session with commit/rollback lifecycle."""
    db_manager: DatabaseManager | None = getattr(request.app.state, "db", None)
    if db_manager is None or not db_manager.is_initialized:
        raise ServiceUnavailableError(
            "Database session manager is not initialized.",
            error_code="DATABASE_UNAVAILABLE",
        )
    async for db_session in db_manager.session():
        yield db_session
