"""Stage 10 API endpoints for evaluation datasets, readiness, runs, comparison & human review."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_app_settings,
    get_current_active_user,
    get_db,
    get_embedding_service,
    get_local_lora_generator,
)
from app.api.v1.endpoints.generation import get_ai_provider_factory
from app.core.config import Settings
from app.models.user import User
from app.schemas.evaluation import (
    AddEvaluationExamplesRequest,
    CompareEvaluationRequest,
    CompareEvaluationResponse,
    CreateEvaluationDatasetRequest,
    CreateEvaluationRunRequest,
    CreateHumanReviewRequest,
    EvaluationCapabilitiesResponse,
    EvaluationConfigValidateRequest,
    EvaluationConfigValidationResponse,
    EvaluationDatasetDeleteResponse,
    EvaluationDatasetDetailResponse,
    EvaluationDatasetResponse,
    EvaluationExampleResponse,
    EvaluationRunResponse,
    EvaluationRunResultsResponse,
    HumanReviewResponse,
    ResultReviewsResponse,
)
from app.services.ai.provider_factory import AIProviderFactory
from app.services.evaluation.comparison_service import ComparisonService
from app.services.evaluation.dataset_service import EvaluationDatasetService
from app.services.evaluation.evaluation_runner import EvaluationRunnerService, to_run_response
from app.services.evaluation.human_review import HumanReviewService
from app.services.evaluation.metric_registry import inspect_evaluation_capabilities
from app.services.finetuning.local_inference import BaseLocalLoRAGenerator
from app.services.rag.embedding_service import BaseEmbeddingService

router = APIRouter(prefix="/evaluations")


def _has_provider_override(factory: AIProviderFactory) -> bool:
    return type(factory) is not AIProviderFactory


@router.get(
    "/capabilities",
    response_model=EvaluationCapabilitiesResponse,
    summary="Inspect Evaluation Method & Metric Availability",
    description="Report genuine availability of Standard LLM, RAG, Local LoRA, and automated metrics.",
)
async def get_evaluation_capabilities(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    provider_factory: AIProviderFactory = Depends(get_ai_provider_factory),
    embedding_service: BaseEmbeddingService = Depends(get_embedding_service),
    local_lora_generator: BaseLocalLoRAGenerator = Depends(get_local_lora_generator),
) -> EvaluationCapabilitiesResponse:
    return await inspect_evaluation_capabilities(
        db,
        settings,
        current_user=current_user,
        embedding_service=embedding_service,
        has_provider_override=_has_provider_override(provider_factory),
        local_lora_generator=local_lora_generator,
    )


@router.post(
    "/datasets",
    response_model=EvaluationDatasetDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Evaluation Dataset",
    description="Create an evaluation dataset manually or by importing a seeded slice from a Stage 7 dataset.",
)
async def create_evaluation_dataset(
    payload: CreateEvaluationDatasetRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EvaluationDatasetDetailResponse:
    return await EvaluationDatasetService(db, settings).create_dataset(payload, current_user)


@router.get(
    "/datasets",
    response_model=list[EvaluationDatasetResponse],
    summary="List Evaluation Datasets",
)
async def list_evaluation_datasets(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[EvaluationDatasetResponse]:
    return await EvaluationDatasetService(db, settings).list_datasets(current_user)


@router.get(
    "/datasets/{dataset_id}",
    response_model=EvaluationDatasetDetailResponse,
    summary="Get Evaluation Dataset Details",
)
async def get_evaluation_dataset(
    dataset_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EvaluationDatasetDetailResponse:
    return await EvaluationDatasetService(db, settings).get_dataset_detail(
        dataset_id, current_user
    )


@router.post(
    "/datasets/{dataset_id}/examples",
    response_model=EvaluationDatasetDetailResponse,
    summary="Add Examples to Evaluation Dataset",
)
async def add_evaluation_examples(
    dataset_id: uuid.UUID,
    payload: AddEvaluationExamplesRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EvaluationDatasetDetailResponse:
    return await EvaluationDatasetService(db, settings).add_examples(
        dataset_id, payload, current_user
    )


@router.get(
    "/datasets/{dataset_id}/examples",
    response_model=list[EvaluationExampleResponse],
    summary="List Examples in Evaluation Dataset",
)
async def list_evaluation_examples(
    dataset_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[EvaluationExampleResponse]:
    detail = await EvaluationDatasetService(db, settings).get_dataset_detail(
        dataset_id, current_user
    )
    return detail.examples


@router.delete(
    "/datasets/{dataset_id}",
    response_model=EvaluationDatasetDeleteResponse,
    summary="Delete Evaluation Dataset",
)
async def delete_evaluation_dataset(
    dataset_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EvaluationDatasetDeleteResponse:
    return await EvaluationDatasetService(db, settings).delete_dataset(dataset_id, current_user)


@router.post(
    "/config/validate",
    response_model=EvaluationConfigValidationResponse,
    summary="Validate Evaluation Run Configuration",
)
async def validate_evaluation_config(
    payload: EvaluationConfigValidateRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    provider_factory: AIProviderFactory = Depends(get_ai_provider_factory),
    embedding_service: BaseEmbeddingService = Depends(get_embedding_service),
    local_lora_generator: BaseLocalLoRAGenerator = Depends(get_local_lora_generator),
) -> EvaluationConfigValidationResponse:
    runner = EvaluationRunnerService(
        db,
        settings,
        provider_factory=provider_factory,
        embedding_service=embedding_service,
        local_lora_generator=local_lora_generator,
        has_provider_override=_has_provider_override(provider_factory),
    )
    return await runner.validate_config(payload, current_user)


@router.post(
    "/runs",
    response_model=EvaluationRunResultsResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create and Execute Evaluation Run",
)
async def create_evaluation_run(
    payload: CreateEvaluationRunRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    provider_factory: AIProviderFactory = Depends(get_ai_provider_factory),
    embedding_service: BaseEmbeddingService = Depends(get_embedding_service),
    local_lora_generator: BaseLocalLoRAGenerator = Depends(get_local_lora_generator),
) -> EvaluationRunResultsResponse:
    runner = EvaluationRunnerService(
        db,
        settings,
        provider_factory=provider_factory,
        embedding_service=embedding_service,
        local_lora_generator=local_lora_generator,
        has_provider_override=_has_provider_override(provider_factory),
    )
    return await runner.create_and_execute_run(payload, current_user)


@router.get(
    "/runs",
    response_model=list[EvaluationRunResponse],
    summary="List Evaluation Runs",
)
async def list_evaluation_runs(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[EvaluationRunResponse]:
    return await EvaluationRunnerService(db, settings).list_runs(current_user)


@router.get(
    "/runs/{run_id}",
    response_model=EvaluationRunResponse,
    summary="Get Evaluation Run Status",
)
async def get_evaluation_run(
    run_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EvaluationRunResponse:
    run = await EvaluationRunnerService(db, settings).require_owned_run(run_id, current_user)
    return to_run_response(run)


@router.post(
    "/runs/{run_id}/cancel",
    response_model=EvaluationRunResponse,
    summary="Cancel Active Evaluation Run",
)
async def cancel_evaluation_run(
    run_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EvaluationRunResponse:
    return await EvaluationRunnerService(db, settings).cancel_run(run_id, current_user)


@router.get(
    "/runs/{run_id}/results",
    response_model=EvaluationRunResultsResponse,
    summary="Get Evaluation Run Results",
)
async def get_evaluation_run_results(
    run_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EvaluationRunResultsResponse:
    return await EvaluationRunnerService(db, settings).get_run_results(run_id, current_user)


@router.post(
    "/compare",
    response_model=CompareEvaluationResponse,
    summary="Compare Evaluation Methods Side-by-Side",
)
async def compare_evaluation_methods(
    payload: CompareEvaluationRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> CompareEvaluationResponse:
    return await ComparisonService(db).compare(payload, current_user)


@router.post(
    "/results/{result_id}/reviews",
    response_model=HumanReviewResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit Human Evaluation Review",
)
async def create_human_review(
    result_id: uuid.UUID,
    payload: CreateHumanReviewRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> HumanReviewResponse:
    return await HumanReviewService(db).create_review(result_id, payload, current_user)


@router.get(
    "/results/{result_id}/reviews",
    response_model=ResultReviewsResponse,
    summary="List Human Evaluation Reviews for Result",
)
async def list_human_reviews(
    result_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> ResultReviewsResponse:
    return await HumanReviewService(db).list_reviews_for_result(result_id, current_user)
