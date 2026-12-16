"""Pydantic v2 schemas for real user-scoped dashboard statistics and recent activity."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.generation import GeneratedPostResponse


class DashboardSummaryResponse(BaseModel):
    """Real database-backed analytics for the authenticated user's dashboard."""

    total_posts: int
    posts_this_week: int
    posts_this_month: int
    total_favorites: int
    most_used_tone: str | None = None
    most_used_format: str | None = None
    mode_breakdown: dict[str, int] = Field(default_factory=dict)
    provider_breakdown: dict[str, int] = Field(default_factory=dict)
    datasets_count: int = 0
    evaluation_runs_count: int = 0
    recent_posts: list[GeneratedPostResponse] = Field(default_factory=list)


class UserActivityItemResponse(BaseModel):
    """Compact non-sensitive historical workspace activity event."""

    id: uuid.UUID
    event_type: str
    resource_type: str | None = None
    resource_id: uuid.UUID | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class DashboardActivityResponse(BaseModel):
    """Paginated/bounded recent activity list returned by `GET /api/v1/dashboard/activity`."""

    items: list[UserActivityItemResponse]
    total: int
