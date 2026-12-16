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
from app.schemas.dataset import (
    DatasetDeleteResponse,
    DatasetListResponse,
    DatasetRecordResponse,
    DatasetRecordsListResponse,
    DatasetSummaryResponse,
)
from app.schemas.generation import (
    GeneratePostRequest,
    GeneratedPostResponse,
    GenerationMetadataResponse,
    RegeneratePostRequest,
    UpdateGeneratedPostRequest,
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
    "GeneratePostRequest",
    "GeneratedPostResponse",
    "GenerationMetadataResponse",
    "RegeneratePostRequest",
    "UpdateGeneratedPostRequest",
    "DatasetDeleteResponse",
    "DatasetListResponse",
    "DatasetRecordResponse",
    "DatasetRecordsListResponse",
    "DatasetSummaryResponse",
]
