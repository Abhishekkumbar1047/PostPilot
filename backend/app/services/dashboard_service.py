"""Stage 11 service aggregating real user-scoped dashboard analytics & historical activity."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.repositories.activity_repository import ActivityRepository
from app.repositories.generation_repository import GenerationRepository
from app.schemas.dashboard import (
    DashboardActivityResponse,
    DashboardSummaryResponse,
    UserActivityItemResponse,
)
from app.services.ai.generation_service import to_generated_post_response


class DashboardService:
    """Computes genuine workspace statistics and historical activity for `current_user`."""

    def __init__(self, session: AsyncSession) -> None:
        self.gen_repo = GenerationRepository(session)
        self.activity_repo = ActivityRepository(session)

    async def get_summary(self, current_user: User) -> DashboardSummaryResponse:
        """Return real aggregated post/dataset/evaluation stats for `current_user`."""
        raw = await self.gen_repo.get_dashboard_summary_data(current_user.id)
        recent = [
            to_generated_post_response(post, post.generation_run)
            for post in raw["recent_posts"]
        ]
        return DashboardSummaryResponse(
            total_posts=raw["total_posts"],
            posts_this_week=raw["posts_this_week"],
            posts_this_month=raw["posts_this_month"],
            total_favorites=raw["total_favorites"],
            most_used_tone=raw["most_used_tone"],
            most_used_format=raw["most_used_format"],
            mode_breakdown=raw["mode_breakdown"],
            provider_breakdown=raw["provider_breakdown"],
            datasets_count=raw["datasets_count"],
            evaluation_runs_count=raw["evaluation_runs_count"],
            recent_posts=recent,
        )

    async def list_activity(
        self, current_user: User, *, limit: int = 20
    ) -> DashboardActivityResponse:
        """Return persisted recent workspace events strictly owned by `current_user`."""
        rows, total = await self.activity_repo.list_for_user(current_user.id, limit=limit)
        items = [
            UserActivityItemResponse(
                id=row.id,
                event_type=row.event_type,
                resource_type=row.resource_type,
                resource_id=row.resource_id,
                metadata=dict(row.metadata_json or {}),
                created_at=row.created_at,
            )
            for row in rows
        ]
        return DashboardActivityResponse(items=items, total=total)
