"""Stage 9 API endpoints for optional hardware-aware LoRA/QLoRA fine-tuning & adapters."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_app_settings,
    get_current_active_user,
    get_db,
    get_finetuning_trainer,
    get_hardware_probe,
)
from app.core.config import Settings
from app.models.user import User
from app.schemas.finetuning import (
    AdapterDeleteResponse,
    ConfigValidationResponse,
    CreateFineTuningJobRequest,
    DatasetPreparationResponse,
    FineTunedAdapterResponse,
    FineTuningConfigValidateRequest,
    FineTuningJobResponse,
    HardwareCapabilitiesResponse,
    PrepareFineTuningDatasetRequest,
)
from app.services.finetuning.adapter_manager import AdapterManager
from app.services.finetuning.configuration import validate_finetuning_configuration
from app.services.finetuning.dataset_preparation import FineTuningDatasetPreparer
from app.services.finetuning.hardware_check import BaseHardwareProbe, evaluate_capabilities
from app.services.finetuning.trainer import BaseFineTuningTrainer
from app.services.finetuning.training_manager import TrainingManager

router = APIRouter(prefix="/finetuning")


@router.get(
    "/capabilities",
    response_model=HardwareCapabilitiesResponse,
    summary="Inspect Fine-Tuning Hardware & Dependency Readiness",
    description="Detect CPU/GPU, CUDA availability, VRAM, and optional PEFT/bitsandbytes packages safely.",
)
async def get_finetuning_capabilities(
    current_user: User = Depends(get_current_active_user),
    settings: Settings = Depends(get_app_settings),
    probe: BaseHardwareProbe = Depends(get_hardware_probe),
) -> HardwareCapabilitiesResponse:
    """Return honest LoRA/QLoRA runtime readiness without triggering model downloads."""
    _ = current_user
    return evaluate_capabilities(settings, probe=probe)


@router.post(
    "/datasets/prepare",
    response_model=DatasetPreparationResponse,
    summary="Prepare Supervised Fine-Tuning Splits",
    description="Clean, deduplicate, and split an owned Stage 7 dataset into deterministic SFT train/val sets.",
)
async def prepare_finetuning_dataset(
    payload: PrepareFineTuningDatasetRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetPreparationResponse:
    """Prepare SFT instruction/input/output splits strictly from an owned dataset."""
    bundle = await FineTuningDatasetPreparer(db, settings).prepare(payload, current_user)
    return bundle.response


@router.get(
    "/datasets/{dataset_id}/preview",
    response_model=DatasetPreparationResponse,
    summary="Preview Dataset SFT Preparation",
    description="Preview eligible SFT training/validation examples and counts for an owned dataset.",
)
async def preview_finetuning_dataset(
    dataset_id: uuid.UUID,
    val_ratio: float = Query(default=0.15, ge=0.05, le=0.45),
    seed: int = Query(default=42, ge=0, le=2_147_483_647),
    min_content_chars: int = Query(default=15, ge=5, le=200),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetPreparationResponse:
    """Preview dry-run SFT split counts and sample records without writing disk artifacts."""
    req = PrepareFineTuningDatasetRequest(
        dataset_id=dataset_id,
        val_ratio=val_ratio,
        seed=seed,
        min_content_chars=min_content_chars,
        save_splits=False,
    )
    bundle = await FineTuningDatasetPreparer(db, settings).prepare(req, current_user)
    return bundle.response


@router.post(
    "/config/validate",
    response_model=ConfigValidationResponse,
    summary="Validate LoRA or QLoRA Hyperparameters",
    description="Validate LoRA/QLoRA configuration values and report current hardware compatibility.",
)
async def validate_config(
    payload: FineTuningConfigValidateRequest,
    current_user: User = Depends(get_current_active_user),
    settings: Settings = Depends(get_app_settings),
    probe: BaseHardwareProbe = Depends(get_hardware_probe),
) -> ConfigValidationResponse:
    """Validate configuration parameters cleanly even on CPU-only development machines."""
    _ = current_user
    capabilities = evaluate_capabilities(settings, probe=probe)
    return validate_finetuning_configuration(payload, capabilities)


@router.post(
    "/jobs",
    response_model=FineTuningJobResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Launch Isolated Fine-Tuning Job",
    description="Validate config, dataset, and GPU readiness before starting fine-tuning (fails safely on CPU hosts).",
)
async def create_finetuning_job(
    payload: CreateFineTuningJobRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    probe: BaseHardwareProbe = Depends(get_hardware_probe),
    trainer: BaseFineTuningTrainer = Depends(get_finetuning_trainer),
) -> FineTuningJobResponse:
    """Reject unsupported hardware with 503 TRAINING_HARDWARE_UNAVAILABLE; run only if ready."""
    return await TrainingManager(
        db, settings, hardware_probe=probe, trainer=trainer
    ).create_and_start_job(payload, current_user)


@router.get(
    "/jobs",
    response_model=list[FineTuningJobResponse],
    summary="List User Fine-Tuning Jobs",
    description="Return fine-tuning jobs belonging strictly to the authenticated user.",
)
async def list_finetuning_jobs(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[FineTuningJobResponse]:
    return await TrainingManager(db, settings).list_jobs(current_user)


@router.get(
    "/jobs/{job_id}",
    response_model=FineTuningJobResponse,
    summary="Get Fine-Tuning Job Status",
    description="Inspect a specific user-owned fine-tuning job status, config, metrics, or error.",
)
async def get_finetuning_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> FineTuningJobResponse:
    return await TrainingManager(db, settings).get_job(job_id, current_user)


@router.post(
    "/jobs/{job_id}/cancel",
    response_model=FineTuningJobResponse,
    summary="Cancel Active Fine-Tuning Job",
    description="Cancel a queued or running fine-tuning job owned by the caller.",
)
async def cancel_finetuning_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> FineTuningJobResponse:
    return await TrainingManager(db, settings).cancel_job(job_id, current_user)


@router.get(
    "/adapters",
    response_model=list[FineTunedAdapterResponse],
    summary="List Registered Fine-Tuned Adapters",
    description="Return LoRA/QLoRA adapters owned strictly by the authenticated user.",
)
async def list_adapters(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[FineTunedAdapterResponse]:
    return await AdapterManager(db, settings).list_adapters(current_user)


@router.get(
    "/adapters/{adapter_id}",
    response_model=FineTunedAdapterResponse,
    summary="Get Fine-Tuned Adapter Details",
    description="Inspect metadata and artifact verification status of an owned adapter.",
)
async def get_adapter(
    adapter_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> FineTunedAdapterResponse:
    return await AdapterManager(db, settings).get_adapter(adapter_id, current_user)


@router.delete(
    "/adapters/{adapter_id}",
    response_model=AdapterDeleteResponse,
    summary="Delete Fine-Tuned Adapter",
    description="Delete an owned adapter registry record and clean up contained artifact files.",
)
async def delete_adapter(
    adapter_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AdapterDeleteResponse:
    return await AdapterManager(db, settings).delete_adapter(adapter_id, current_user)
