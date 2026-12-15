"""Shared FastAPI dependencies injected across API endpoints."""

from __future__ import annotations

from fastapi import Request

from app.core.config import Settings, get_settings


def get_app_settings(request: Request) -> Settings:
    """Provide application settings from app state or cached fallback."""
    state_settings = getattr(request.app.state, "settings", None)
    if isinstance(state_settings, Settings):
        return state_settings
    return get_settings()


def get_request_id(request: Request) -> str:
    """Return the correlation request ID assigned by `RequestContextMiddleware`."""
    return getattr(request.state, "request_id", "-")
