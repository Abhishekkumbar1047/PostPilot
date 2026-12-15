"""API v1 router aggregating all versioned endpoint groups."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import auth, health

api_router = APIRouter()
api_router.include_router(health.router, tags=["Health & Status"])
api_router.include_router(auth.router, tags=["Authentication"])
