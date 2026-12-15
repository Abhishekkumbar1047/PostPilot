"""Pytest configuration and shared fixtures for backend tests."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_application


@pytest.fixture
def test_settings() -> Settings:
    """Return isolated Settings instance for unit and API tests."""
    return Settings(
        APP_NAME="PostPilot AI",
        APP_VERSION="0.1.0",
        APP_ENV="test",
        DEBUG=True,
        FRONTEND_URL="http://localhost:5173",
        CORS_ORIGINS="http://localhost:3000",
        POSTGRES_HOST="127.0.0.1",
        POSTGRES_PORT=59999,  # unreachable port for fast deterministic health checks
        GROQ_API_KEY="",
        GEMINI_API_KEY="",
        LOG_LEVEL="INFO",
    )


@pytest.fixture
def client(test_settings: Settings) -> Iterator[TestClient]:
    """Provide a FastAPI TestClient wired with isolated test settings."""
    app = create_application(settings=test_settings)
    with TestClient(app) as test_client:
        yield test_client
