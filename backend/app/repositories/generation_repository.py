"""Repository helpers for Stage 6 GenerationRun and GeneratedPost persistence."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.generation import GeneratedPost, GenerationRun
from app.repositories.base import BaseRepository


class GenerationRepository(BaseRepository[GenerationRun]):
    """Data-access layer for AI generation runs and generated posts."""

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

    async def get_post_with_run(self, post_id: uuid.UUID) -> GeneratedPost | None:
        """Fetch a GeneratedPost along with its parent GenerationRun."""
        stmt = (
            select(GeneratedPost)
            .options(selectinload(GeneratedPost.generation_run))
            .where(GeneratedPost.id == post_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
