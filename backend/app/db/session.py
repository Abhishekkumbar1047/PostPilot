"""Async SQLAlchemy engine, session factory, and lifecycle manager."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def _enable_sqlite_foreign_keys(engine: AsyncEngine) -> None:
    """Enforce foreign-key constraints on SQLite connections used in isolated tests."""

    @event.listens_for(engine.sync_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def build_async_engine(settings: Settings, database_url: str | None = None) -> AsyncEngine:
    """Create a configured SQLAlchemy AsyncEngine for PostgreSQL or isolated test DBs."""
    target_url = database_url or settings.effective_database_url
    parsed = make_url(target_url)

    if parsed.get_backend_name() == "sqlite":
        engine = create_async_engine(
            target_url,
            echo=settings.DB_ECHO,
            connect_args={"check_same_thread": False},
        )
        _enable_sqlite_foreign_keys(engine)
        return engine

    connect_args: dict[str, Any] = {}
    if parsed.get_driver_name() == "asyncpg":
        connect_args["timeout"] = settings.DB_CONNECT_TIMEOUT
        if settings.DB_SSL_MODE == "require":
            connect_args["ssl"] = "require"
        elif settings.DB_SSL_MODE == "disable":
            connect_args["ssl"] = False

    return create_async_engine(
        target_url,
        echo=settings.DB_ECHO,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_timeout=settings.DB_POOL_TIMEOUT,
        pool_recycle=settings.DB_POOL_RECYCLE,
        pool_pre_ping=True,
        connect_args=connect_args,
    )


def build_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create an async session factory bound to the given engine."""
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


class DatabaseManager:
    """Manages async database engine initialization, health checks, sessions, and disposal."""

    def __init__(self) -> None:
        self.engine: AsyncEngine | None = None
        self.session_factory: async_sessionmaker[AsyncSession] | None = None
        self._health_timeout: float = 0.5

    @property
    def is_initialized(self) -> bool:
        """Return True when engine and session factory have been created."""
        return self.engine is not None and self.session_factory is not None

    def initialize(self, settings: Settings, database_url: str | None = None) -> None:
        """Initialize the async engine and session factory."""
        if self.engine is not None:
            return
        self.engine = build_async_engine(settings, database_url=database_url)
        self.session_factory = build_session_factory(self.engine)
        self._health_timeout = settings.DB_HEALTH_TIMEOUT
        logger.info("Initialized async database engine (target=%s)", settings.masked_database_url)

    async def dispose(self) -> None:
        """Dispose connection pool cleanly on application shutdown."""
        if self.engine is not None:
            await self.engine.dispose()
            logger.info("Disposed async database engine")
            self.engine = None
            self.session_factory = None

    async def session(self) -> AsyncIterator[AsyncSession]:
        """Yield a request-scoped AsyncSession with rollback on error and cleanup."""
        if self.session_factory is None:
            raise RuntimeError("DatabaseManager is not initialized.")

        async with self.session_factory() as db_session:
            try:
                yield db_session
                await db_session.commit()
            except Exception:
                await db_session.rollback()
                raise
            finally:
                await db_session.close()

    async def check_health(self, timeout_seconds: float | None = None) -> str:
        """Execute `SELECT 1` to verify real database connectivity without raising."""
        if self.engine is None:
            return "disconnected"

        timeout = timeout_seconds if timeout_seconds is not None else self._health_timeout

        async def _ping() -> None:
            assert self.engine is not None
            async with self.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))

        try:
            await asyncio.wait_for(_ping(), timeout=timeout)
            return "connected"
        except (SQLAlchemyError, OSError, asyncio.TimeoutError) as exc:
            logger.warning("Database health check failed (%s)", type(exc).__name__)
            return "disconnected"
