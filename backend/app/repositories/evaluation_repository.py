"""Repository operations for Stage 10 evaluation datasets, examples, runs, results & reviews."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.evaluation_benchmark import (
    EvaluationDataset,
    EvaluationExample,
    EvaluationResult,
    EvaluationRun,
    HumanEvaluation,
)
from app.repositories.base import BaseRepository


class EvaluationDatasetRepository(BaseRepository[EvaluationDataset]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, EvaluationDataset)

    async def list_for_user(self, user_id: uuid.UUID) -> list[EvaluationDataset]:
        stmt = (
            select(EvaluationDataset)
            .where(EvaluationDataset.user_id == user_id)
            .order_by(EvaluationDataset.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_examples(
        self, evaluation_dataset_id: uuid.UUID, *, eligible_only: bool = False
    ) -> list[EvaluationExample]:
        filters = [EvaluationExample.evaluation_dataset_id == evaluation_dataset_id]
        if eligible_only:
            filters.append(EvaluationExample.eligible.is_(True))
        stmt = select(EvaluationExample).where(*filters).order_by(EvaluationExample.created_at.asc())
        return list((await self.session.execute(stmt)).scalars().all())


class EvaluationRunRepository(BaseRepository[EvaluationRun]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, EvaluationRun)

    async def list_for_user(self, user_id: uuid.UUID) -> list[EvaluationRun]:
        stmt = (
            select(EvaluationRun)
            .where(EvaluationRun.user_id == user_id)
            .order_by(EvaluationRun.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_results_for_run(self, evaluation_run_id: uuid.UUID) -> list[EvaluationResult]:
        stmt = (
            select(EvaluationResult)
            .where(EvaluationResult.evaluation_run_id == evaluation_run_id)
            .order_by(EvaluationResult.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_result_by_id(self, result_id: uuid.UUID) -> EvaluationResult | None:
        stmt = select(EvaluationResult).where(EvaluationResult.id == result_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_reviews_for_result(self, result_id: uuid.UUID) -> list[HumanEvaluation]:
        stmt = (
            select(HumanEvaluation)
            .where(HumanEvaluation.evaluation_result_id == result_id)
            .order_by(HumanEvaluation.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_reviews_for_run(self, run_id: uuid.UUID) -> list[HumanEvaluation]:
        stmt = (
            select(HumanEvaluation)
            .where(HumanEvaluation.evaluation_run_id == run_id)
            .order_by(HumanEvaluation.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
