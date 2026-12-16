"""Repository helpers for Stage 6/11 GenerationRun, GeneratedPost history & dashboard analytics."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.dataset import Dataset
from app.models.evaluation_benchmark import EvaluationRun
from app.models.generation import GeneratedPost, GenerationRun
from app.repositories.base import BaseRepository


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class GenerationRepository(BaseRepository[GenerationRun]):
    """Data-access layer for AI generation runs, generated post history, and dashboard metrics."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, GenerationRun)

    async def add_run(self, run: GenerationRun) -> GenerationRun:
        """Persist a new GenerationRun row and flush to obtain its UUID."""
        self.session.add(run)
        await self.session.flush()
        return run

    async def add_post(self, post: GeneratedPost) -> GeneratedPost:
        """Persist a new GeneratedPost row and flush to obtain timestamps/ID."""
        self.session.add(post)
        await self.session.flush()
        return post

    async def get_run_with_post(self, generation_id: uuid.UUID) -> GenerationRun | None:
        """Fetch a GenerationRun along with its linked GeneratedPost."""
        stmt = (
            select(GenerationRun)
            .options(selectinload(GenerationRun.generated_post))
            .where(GenerationRun.id == generation_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_post_with_run(
        self, post_id: uuid.UUID, *, include_deleted: bool = False
    ) -> GeneratedPost | None:
        """Fetch a GeneratedPost along with its parent GenerationRun."""
        stmt = (
            select(GeneratedPost)
            .options(selectinload(GeneratedPost.generation_run))
            .where(GeneratedPost.id == post_id)
        )
        if not include_deleted:
            stmt = stmt.where(GeneratedPost.deleted_at.is_(None))
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_user_posts(
        self,
        user_id: uuid.UUID,
        *,
        search: str | None = None,
        tone: str | None = None,
        post_format: str | None = None,
        provider: str | None = None,
        generation_mode: str | None = None,
        is_saved: bool | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort_by: str = "newest",
        page: int = 1,
        page_size: int = 10,
    ) -> tuple[list[GeneratedPost], int]:
        """Search, filter, sort, and paginate non-deleted generated posts for `user_id`."""
        conditions: list[Any] = [
            GeneratedPost.user_id == user_id,
            GeneratedPost.deleted_at.is_(None),
        ]

        if search and search.strip():
            pattern = f"%{_escape_like(search.strip())}%"
            conditions.append(
                or_(
                    GeneratedPost.topic.ilike(pattern, escape="\\"),
                    GeneratedPost.description.ilike(pattern, escape="\\"),
                    GeneratedPost.content.ilike(pattern, escape="\\"),
                    GeneratedPost.edited_content.ilike(pattern, escape="\\"),
                    GeneratedPost.target_audience.ilike(pattern, escape="\\"),
                )
            )
        if tone and tone != "all":
            conditions.append(GeneratedPost.writing_tone == tone)
        if post_format and post_format != "all":
            conditions.append(GeneratedPost.post_format == post_format)
        if is_saved is not None:
            conditions.append(GeneratedPost.is_saved.is_(is_saved))
        if date_from is not None:
            conditions.append(GeneratedPost.created_at >= date_from)
        if date_to is not None:
            conditions.append(GeneratedPost.created_at <= date_to)

        needs_run_join = bool(
            (provider and provider != "all") or (generation_mode and generation_mode != "all")
        )
        if provider and provider != "all":
            conditions.append(GenerationRun.provider == provider)
        if generation_mode and generation_mode != "all":
            if generation_mode == "rag_few_shot":
                conditions.append(GenerationRun.strategy.like("rag_few_shot%"))
            elif generation_mode == "local_lora":
                conditions.append(GenerationRun.strategy.like("local_lora%"))
            elif generation_mode == "standard":
                conditions.append(
                    and_(
                        not_(GenerationRun.strategy.like("rag_few_shot%")),
                        not_(GenerationRun.strategy.like("local_lora%")),
                    )
                )

        base_filter = and_(*conditions)
        count_stmt = select(func.count()).select_from(GeneratedPost)
        if needs_run_join:
            count_stmt = count_stmt.join(
                GenerationRun, GeneratedPost.generation_run_id == GenerationRun.id
            )
        count_stmt = count_stmt.where(base_filter)
        total = int((await self.session.execute(count_stmt)).scalar_one())

        if sort_by == "oldest":
            order_clauses = (GeneratedPost.created_at.asc(), GeneratedPost.id.asc())
        elif sort_by == "recently_updated":
            order_clauses = (GeneratedPost.updated_at.desc(), GeneratedPost.id.desc())
        else:
            order_clauses = (GeneratedPost.created_at.desc(), GeneratedPost.id.desc())

        bounded_page = max(1, page)
        bounded_size = max(1, min(50, page_size))
        offset = (bounded_page - 1) * bounded_size

        data_stmt = (
            select(GeneratedPost)
            .options(selectinload(GeneratedPost.generation_run))
        )
        if needs_run_join:
            data_stmt = data_stmt.join(
                GenerationRun, GeneratedPost.generation_run_id == GenerationRun.id
            )
        data_stmt = (
            data_stmt.where(base_filter)
            .order_by(*order_clauses)
            .offset(offset)
            .limit(bounded_size)
        )
        rows = list((await self.session.execute(data_stmt)).scalars().all())
        return rows, total

    async def get_dashboard_summary_data(
        self,
        user_id: uuid.UUID,
        *,
        now_utc: datetime | None = None,
    ) -> dict[str, Any]:
        """Compute aggregate Stage 11 dashboard metrics strictly scoped to `user_id`."""
        now = now_utc or datetime.now(timezone.utc)
        week_start = now - timedelta(days=7)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        active_filter = and_(
            GeneratedPost.user_id == user_id,
            GeneratedPost.deleted_at.is_(None),
        )

        total_posts = int(
            (
                await self.session.execute(
                    select(func.count()).select_from(GeneratedPost).where(active_filter)
                )
            ).scalar_one()
        )
        posts_this_week = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(GeneratedPost)
                    .where(and_(active_filter, GeneratedPost.created_at >= week_start))
                )
            ).scalar_one()
        )
        posts_this_month = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(GeneratedPost)
                    .where(and_(active_filter, GeneratedPost.created_at >= month_start))
                )
            ).scalar_one()
        )
        total_favorites = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(GeneratedPost)
                    .where(and_(active_filter, GeneratedPost.is_saved.is_(True)))
                )
            ).scalar_one()
        )

        tone_row = (
            await self.session.execute(
                select(GeneratedPost.writing_tone, func.count(GeneratedPost.id).label("cnt"))
                .where(and_(active_filter, GeneratedPost.writing_tone.is_not(None)))
                .group_by(GeneratedPost.writing_tone)
                .order_by(func.count(GeneratedPost.id).desc(), GeneratedPost.writing_tone.asc())
                .limit(1)
            )
        ).first()
        most_used_tone = str(tone_row[0]) if tone_row and tone_row[0] else None

        format_row = (
            await self.session.execute(
                select(GeneratedPost.post_format, func.count(GeneratedPost.id).label("cnt"))
                .where(and_(active_filter, GeneratedPost.post_format.is_not(None)))
                .group_by(GeneratedPost.post_format)
                .order_by(func.count(GeneratedPost.id).desc(), GeneratedPost.post_format.asc())
                .limit(1)
            )
        ).first()
        most_used_format = str(format_row[0]) if format_row and format_row[0] else None

        strategy_rows = (
            await self.session.execute(
                select(
                    GenerationRun.strategy,
                    GenerationRun.provider,
                    func.count(GeneratedPost.id),
                )
                .join(GenerationRun, GeneratedPost.generation_run_id == GenerationRun.id)
                .where(active_filter)
                .group_by(GenerationRun.strategy, GenerationRun.provider)
            )
        ).all()

        mode_breakdown: dict[str, int] = {}
        provider_breakdown: dict[str, int] = {}
        for strategy, prov, cnt_raw in strategy_rows:
            cnt = int(cnt_raw)
            strat_str = str(strategy or "")
            if strat_str.startswith("rag_few_shot"):
                mode_key = "rag_few_shot"
            elif strat_str.startswith("local_lora"):
                mode_key = "local_lora"
            else:
                mode_key = "standard"
            mode_breakdown[mode_key] = mode_breakdown.get(mode_key, 0) + cnt
            if prov:
                prov_key = str(prov)
                provider_breakdown[prov_key] = provider_breakdown.get(prov_key, 0) + cnt

        datasets_count = int(
            (
                await self.session.execute(
                    select(func.count()).select_from(Dataset).where(Dataset.user_id == user_id)
                )
            ).scalar_one()
        )
        evaluation_runs_count = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(EvaluationRun)
                    .where(EvaluationRun.user_id == user_id)
                )
            ).scalar_one()
        )

        recent_posts = list(
            (
                await self.session.execute(
                    select(GeneratedPost)
                    .options(selectinload(GeneratedPost.generation_run))
                    .where(active_filter)
                    .order_by(GeneratedPost.created_at.desc(), GeneratedPost.id.desc())
                    .limit(5)
                )
            )
            .scalars()
            .all()
        )

        return {
            "total_posts": total_posts,
            "posts_this_week": posts_this_week,
            "posts_this_month": posts_this_month,
            "total_favorites": total_favorites,
            "most_used_tone": most_used_tone,
            "most_used_format": most_used_format,
            "mode_breakdown": mode_breakdown,
            "provider_breakdown": provider_breakdown,
            "datasets_count": datasets_count,
            "evaluation_runs_count": evaluation_runs_count,
            "recent_posts": recent_posts,
        }
