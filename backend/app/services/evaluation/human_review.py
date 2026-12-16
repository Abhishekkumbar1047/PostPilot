"""Human evaluation review workflow scoped strictly to authenticated owners."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.models.evaluation_benchmark import HumanEvaluation
from app.models.user import User
from app.repositories.evaluation_repository import EvaluationRunRepository
from app.schemas.evaluation import (
    CreateHumanReviewRequest,
    HumanReviewResponse,
    ResultReviewsResponse,
)

_DIMENSIONS = (
    "relevance",
    "readability",
    "professional_tone",
    "engagement_potential",
    "originality",
    "overall_quality",
)


def _to_review_response(row: HumanEvaluation) -> HumanReviewResponse:
    return HumanReviewResponse(
        id=row.id,
        evaluation_result_id=row.evaluation_result_id,
        evaluation_run_id=row.evaluation_run_id,
        reviewer_user_id=row.reviewer_user_id,
        relevance=row.relevance,
        readability=row.readability,
        professional_tone=row.professional_tone,
        engagement_potential=row.engagement_potential,
        originality=row.originality,
        overall_quality=row.overall_quality,
        comment=row.comment,
        created_at=row.created_at,
    )


class HumanReviewService:
    """Manages explicit 1-5 Likert reviews tied to authenticated reviewers."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = EvaluationRunRepository(session)

    async def create_review(
        self,
        result_id: uuid.UUID,
        payload: CreateHumanReviewRequest,
        current_user: User,
    ) -> HumanReviewResponse:
        res = await self.repo.get_result_by_id(result_id)
        if res is None:
            raise NotFoundError(
                "Evaluation result not found.", error_code="EVALUATION_RESULT_NOT_FOUND"
            )
        if res.user_id != current_user.id:
            raise ForbiddenError(
                "You do not have permission to review another user's evaluation result.",
                error_code="EVALUATION_ACCESS_DENIED",
            )
        if res.status != "completed" or not res.generated_content:
            raise BadRequestError(
                "Cannot submit a human review for a failed or unavailable output.",
                error_code="RESULT_NOT_REVIEWABLE",
            )

        review = HumanEvaluation(
            evaluation_result_id=res.id,
            evaluation_run_id=res.evaluation_run_id,
            reviewer_user_id=current_user.id,
            relevance=payload.relevance,
            readability=payload.readability,
            professional_tone=payload.professional_tone,
            engagement_potential=payload.engagement_potential,
            originality=payload.originality,
            overall_quality=payload.overall_quality,
            comment=payload.comment,
        )
        self.session.add(review)
        await self.session.commit()
        await self.session.refresh(review)
        return _to_review_response(review)

    async def list_reviews_for_result(
        self, result_id: uuid.UUID, current_user: User
    ) -> ResultReviewsResponse:
        res = await self.repo.get_result_by_id(result_id)
        if res is None:
            raise NotFoundError(
                "Evaluation result not found.", error_code="EVALUATION_RESULT_NOT_FOUND"
            )
        if res.user_id != current_user.id:
            raise ForbiddenError(
                "You do not have permission to view another user's reviews.",
                error_code="EVALUATION_ACCESS_DENIED",
            )

        reviews = await self.repo.list_reviews_for_result(result_id)
        averages: dict[str, float] = {}
        if reviews:
            for dim in _DIMENSIONS:
                averages[dim] = round(
                    sum(float(getattr(r, dim)) for r in reviews) / len(reviews), 2
                )
        return ResultReviewsResponse(
            evaluation_result_id=result_id,
            count=len(reviews),
            dimension_averages=averages,
            reviews=[_to_review_response(r) for r in reviews],
        )
