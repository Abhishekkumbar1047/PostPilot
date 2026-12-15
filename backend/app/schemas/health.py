"""Schemas for health checks and generation backend capability status."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Response payload for `GET /api/v1/health`."""

    status: Literal["ok", "degraded"] = Field(description="Overall API service health status.")
    app_name: str
    version: str
    environment: str
    database: str = Field(description="PostgreSQL connectivity status.")
    faiss_index_loaded: bool
    faiss_vector_count: int = Field(ge=0)
    local_lora_loaded: bool
    local_base_model: str
    groq_configured: bool
    gemini_configured: bool
    timestamp: datetime


class BackendCapabilityStatus(BaseModel):
    """Readiness details for a single generation strategy backend."""

    strategy: str
    provider: str
    model_name: str
    available: bool
    mode: Literal["external_api", "local_inference"]
    reason: str | None = None


class ModelsStatusResponse(BaseModel):
    """Response payload for `GET /api/v1/models/status`."""

    status: Literal["ok", "partial"]
    embedding_model: str
    faiss_index_path: str
    faiss_index_exists: bool
    lora_adapter_path: str
    lora_adapter_exists: bool
    backends: dict[str, BackendCapabilityStatus]
