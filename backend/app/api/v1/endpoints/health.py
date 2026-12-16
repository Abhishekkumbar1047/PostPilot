"""Health check and model capability status endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse

from app.api.dependencies import get_app_settings
from app.core.config import Settings
from app.db.session import DatabaseManager
from app.schemas.health import (
    BackendCapabilityStatus,
    HealthResponse,
    ModelsStatusResponse,
)

router = APIRouter()


async def check_database_connectivity(request: Request, settings: Settings) -> str:
    """Check PostgreSQL connectivity via the initialized async SQLAlchemy engine."""
    db_manager: DatabaseManager | None = getattr(request.app.state, "db", None)
    if db_manager is None or not db_manager.is_initialized:
        return "disconnected"
    return await db_manager.check_health(timeout_seconds=settings.DB_HEALTH_TIMEOUT)


def _has_model_artifacts(path: Path) -> bool:
    """Return True if an artifact file or non-empty directory exists (ignoring `.gitkeep`)."""
    if path.is_file():
        return True
    if path.is_dir():
        return any(child.name != ".gitkeep" for child in path.iterdir())
    return False


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health Check",
    description="Check API server readiness, database reachability, FAISS index, and model config.",
)
async def health_check(
    request: Request,
    settings: Settings = Depends(get_app_settings),
) -> HealthResponse:
    """Return current backend health and subsystem readiness status."""
    db_status = await check_database_connectivity(request, settings)

    return HealthResponse(
        status="ok",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        database=db_status,
        faiss_index_loaded=False,
        faiss_vector_count=0,
        local_lora_loaded=False,
        local_base_model=settings.BASE_MODEL_NAME,
        groq_configured=settings.is_groq_configured,
        gemini_configured=settings.is_gemini_configured,
        timestamp=datetime.now(timezone.utc),
    )


@router.get(
    "/health/live",
    summary="Liveness Probe",
    description="Lightweight process liveness probe returning 200 when the ASGI worker responds.",
)
async def liveness_probe(
    settings: Settings = Depends(get_app_settings),
) -> dict[str, str]:
    """Verify worker process liveness without querying external dependencies."""
    return {
        "status": "alive",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get(
    "/health/ready",
    summary="Readiness Probe",
    description="Database readiness probe returning 200 when connected and 503 when unavailable.",
)
async def readiness_probe(
    request: Request,
    settings: Settings = Depends(get_app_settings),
) -> JSONResponse:
    """Verify database connectivity cleanly without exposing connection strings."""
    db_status = await check_database_connectivity(request, settings)
    ready = db_status == "connected"
    return JSONResponse(
        status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "status": "ready" if ready else "not_ready",
            "database": db_status,
            "groq_configured": settings.is_groq_configured,
            "gemini_configured": settings.is_gemini_configured,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


@router.get(
    "/models/status",
    response_model=ModelsStatusResponse,
    summary="Model & Generation Backends Status",
    description="Return detailed capability matrix for rag_groq, rag_gemini, and local_lora.",
)
async def models_status(
    settings: Settings = Depends(get_app_settings),
) -> ModelsStatusResponse:
    """Report configuration and artifact availability across generation paradigms."""
    faiss_path = settings.resolve_project_path(settings.FAISS_INDEX_PATH)
    lora_path = settings.resolve_project_path(settings.LORA_ADAPTER_PATH)

    faiss_exists = _has_model_artifacts(faiss_path)
    lora_exists = _has_model_artifacts(lora_path)

    backends = {
        "rag_groq": BackendCapabilityStatus(
            strategy="rag_few_shot",
            provider="groq",
            model_name=settings.GROQ_DEFAULT_MODEL,
            available=settings.is_groq_configured and faiss_exists,
            mode="external_api",
            reason=(
                None
                if (settings.is_groq_configured and faiss_exists)
                else (
                    "GROQ_API_KEY is not configured."
                    if not settings.is_groq_configured
                    else "FAISS index artifact not found; build index in retrieval stage."
                )
            ),
        ),
        "rag_gemini": BackendCapabilityStatus(
            strategy="rag_few_shot",
            provider="gemini",
            model_name=settings.GEMINI_DEFAULT_MODEL,
            available=settings.is_gemini_configured and faiss_exists,
            mode="external_api",
            reason=(
                None
                if (settings.is_gemini_configured and faiss_exists)
                else (
                    "GEMINI_API_KEY is not configured."
                    if not settings.is_gemini_configured
                    else "FAISS index artifact not found; build index in retrieval stage."
                )
            ),
        ),
        "local_lora": BackendCapabilityStatus(
            strategy="local_lora",
            provider="local_peft",
            model_name=settings.BASE_MODEL_NAME,
            available=lora_exists,
            mode="local_inference",
            reason=(
                None
                if lora_exists
                else "Local LoRA adapter weights not found; train or place adapter artifacts."
            ),
        ),
    }

    overall = "ok" if any(b.available for b in backends.values()) else "partial"

    return ModelsStatusResponse(
        status=overall,
        embedding_model=settings.EMBEDDING_MODEL_NAME,
        faiss_index_path=settings.FAISS_INDEX_PATH,
        faiss_index_exists=faiss_exists,
        lora_adapter_path=settings.LORA_ADAPTER_PATH,
        lora_adapter_exists=lora_exists,
        backends=backends,
    )
