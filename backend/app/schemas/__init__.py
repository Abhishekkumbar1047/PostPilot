"""Pydantic v2 request and response schema definitions."""

from app.schemas.auth import (
    AuthResponse,
    LogoutResponse,
    RefreshTokenRequest,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.schemas.health import (
    BackendCapabilityStatus,
    HealthResponse,
    ModelsStatusResponse,
)

__all__ = [
    "AuthResponse",
    "LogoutResponse",
    "RefreshTokenRequest",
    "TokenResponse",
    "UserLoginRequest",
    "UserRegisterRequest",
    "UserResponse",
    "BackendCapabilityStatus",
    "HealthResponse",
    "ModelsStatusResponse",
]
