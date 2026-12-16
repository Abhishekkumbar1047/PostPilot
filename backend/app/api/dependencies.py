"""Shared FastAPI dependencies injected across API endpoints."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenError, ServiceUnavailableError, UnauthorizedError
from app.core.security import decode_token
from app.db.session import DatabaseManager
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.services.finetuning.hardware_check import BaseHardwareProbe, DefaultHardwareProbe
from app.services.finetuning.local_inference import (
    BaseLocalLoRAGenerator,
    DefaultLocalLoRAGenerator,
)
from app.services.finetuning.trainer import BaseFineTuningTrainer, ExternalGPUTrainerRunner
from app.services.rag.embedding_service import (
    BaseEmbeddingService,
    SentenceTransformerEmbeddingService,
)

_bearer_scheme = HTTPBearer(auto_error=False)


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


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> User:
    """Authenticate Bearer JWT access token and return the corresponding active User."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Authentication credentials were not provided.")

    claims = decode_token(credentials.credentials, settings, expected_type="access")
    try:
        user_id = uuid.UUID(str(claims["sub"]))
    except (KeyError, ValueError) as exc:
        raise UnauthorizedError("Invalid authentication token subject.") from exc

    user = await UserRepository(db).get_by_id(user_id)
    if user is None:
        raise UnauthorizedError("Invalid or expired authentication token.")
    if not user.is_active:
        raise ForbiddenError("User account is inactive.", error_code="INACTIVE_USER")
    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Alias dependency ensuring the authenticated user is active."""
    return current_user


def get_embedding_service(
    settings: Settings = Depends(get_app_settings),
) -> BaseEmbeddingService:
    """Provide reusable CPU SentenceTransformer embedding service (overridable in tests)."""
    return SentenceTransformerEmbeddingService(settings)


def get_hardware_probe() -> BaseHardwareProbe:
    """Provide CPU-safe hardware & ML dependency probe (overridable in tests)."""
    return DefaultHardwareProbe()


def get_finetuning_trainer() -> BaseFineTuningTrainer:
    """Provide fine-tuning trainer runner failing closed on CPU hosts (overridable in tests)."""
    return ExternalGPUTrainerRunner()


def get_local_lora_generator() -> BaseLocalLoRAGenerator:
    """Provide local LoRA adapter inference generator (overridable in tests)."""
    return DefaultLocalLoRAGenerator()
