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
from app.schemas.finetuning import (
    AdapterDeleteResponse,
    ConfigValidationResponse,
    CreateFineTuningJobRequest,
    DatasetPreparationResponse,
    FineTunedAdapterResponse,
    FineTuningConfigValidateRequest,
    FineTuningJobResponse,
    HardwareCapabilitiesResponse,
    PrepareFineTuningDatasetRequest,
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
from app.schemas.rag import (
    DatasetIndexDeleteResponse,
    DatasetIndexResponse,
    RAGRetrieveRequest,
    RAGRetrieveResponse,
    RetrievalSummaryResponse,
    RetrievedExampleProvenance,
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
    "DatasetIndexDeleteResponse",
    "DatasetIndexResponse",
    "RAGRetrieveRequest",
    "RAGRetrieveResponse",
    "RetrievalSummaryResponse",
    "RetrievedExampleProvenance",
    "AdapterDeleteResponse",
    "ConfigValidationResponse",
    "CreateFineTuningJobRequest",
    "DatasetPreparationResponse",
    "FineTunedAdapterResponse",
    "FineTuningConfigValidateRequest",
    "FineTuningJobResponse",
    "HardwareCapabilitiesResponse",
    "PrepareFineTuningDatasetRequest",
]
