"""FastAPI application entrypoint and factory for PostPilot AI."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import RequestContextMiddleware
from app.db.session import DatabaseManager


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown lifecycle hooks."""
    logger = get_logger("app.lifecycle")
    settings: Settings = app.state.settings
    db_manager: DatabaseManager = app.state.db
    logger.info(
        "Starting %s v%s (env=%s, api_prefix=%s)",
        settings.APP_NAME,
        settings.APP_VERSION,
        settings.APP_ENV,
        settings.API_V1_PREFIX,
    )
    settings.validate_runtime_security()
    db_manager.initialize(settings)
    db_status = await db_manager.check_health()
    logger.info("Database readiness at startup: %s", db_status)
    try:
        yield
    finally:
        await db_manager.dispose()
        logger.info("Shutting down %s", settings.APP_NAME)


def create_application(settings: Settings | None = None) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()
    configure_logging(level=resolved_settings.LOG_LEVEL, log_json=resolved_settings.LOG_JSON)

    application = FastAPI(
        title=resolved_settings.APP_NAME,
        version=resolved_settings.APP_VERSION,
        description=(
            "Backend API for PostPilot AI — Personalized LinkedIn Post Generator "
            "comparing Retrieval-Based Few-Shot Prompting and Local LoRA Fine-Tuning."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url=f"{resolved_settings.API_V1_PREFIX}/openapi.json",
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    application.state.db = DatabaseManager()

    # Middleware ordering: CORSMiddleware outermost so error/preflight responses include CORS headers
    application.add_middleware(RequestContextMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Accept"],
        expose_headers=["X-Request-ID", "X-Process-Time-Ms", "Retry-After"],
    )

    register_exception_handlers(application)
    application.include_router(api_router, prefix=resolved_settings.API_V1_PREFIX)

    @application.get("/", tags=["Root"], summary="Service Root")
    async def root() -> dict[str, str]:
        """Return basic service metadata and navigation paths."""
        return {
            "service": resolved_settings.APP_NAME,
            "version": resolved_settings.APP_VERSION,
            "environment": resolved_settings.APP_ENV,
            "api_v1_prefix": resolved_settings.API_V1_PREFIX,
            "health": f"{resolved_settings.API_V1_PREFIX}/health",
            "docs": "/docs",
        }

    return application


app = create_application()
