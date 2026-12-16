"""Stage 11 endpoints for real user-scoped dashboard statistics & historical activity."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_active_user, get_db
from app.models.user import User
from app.schemas.dashboard import DashboardActivityResponse, DashboardSummaryResponse
from app.services.dashboard_service import DashboardService

router = APIRouter(prefix="/dashboard")


@router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
    summary="Get Dashboard Summary Analytics",
    description="Return aggregated user-scoped post, favorite, mode, dataset, and evaluation statistics.",
)
async def get_dashboard_summary(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> DashboardSummaryResponse:
    """Compute and return genuine SQL-aggregated dashboard stats for `current_user`."""
    return await DashboardService(db).get_summary(current_user)


@router.get(
    "/activity",
    response_model=DashboardActivityResponse,
    summary="Get Recent User Activity",
    description="Return bounded persisted workspace activity events owned strictly by the authenticated user.",
)
async def get_dashboard_activity(
    limit: int = Query(default=15, ge=1, le=50),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> DashboardActivityResponse:
    """Return recent persisted historical activity for `current_user`."""
    return await DashboardService(db).list_activity(current_user, limit=limit)
