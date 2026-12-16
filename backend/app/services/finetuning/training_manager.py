"""Hardware-gated LoRA/QLoRA fine-tuning job lifecycle orchestration."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import anyio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    AppException,
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.core.logging import get_logger
from app.models.finetuning import FineTunedAdapter, FineTuningJob
from app.models.user import User
from app.repositories.finetuning_repository import (
    FineTunedAdapterRepository,
    FineTuningJobRepository,
)
from app.schemas.finetuning import (
    CreateFineTuningJobRequest,
    FineTuningConfigValidateRequest,
    FineTuningJobResponse,
)
from app.services.activity_service import ActivityService
from app.services.finetuning.adapter_manager import (
    delete_adapter_artifacts_on_disk,
    verify_adapter_artifacts_on_disk,
)
from app.services.finetuning.base import resolve_user_scoped_dir
from app.services.finetuning.configuration import validate_finetuning_configuration
from app.services.finetuning.dataset_preparation import FineTuningDatasetPreparer
from app.services.finetuning.hardware_check import BaseHardwareProbe, evaluate_capabilities
from app.services.finetuning.trainer import BaseFineTuningTrainer, ExternalGPUTrainerRunner

logger = get_logger(__name__)


def _to_job_response(job: FineTuningJob) -> FineTuningJobResponse:
    return FineTuningJobResponse(
        id=job.id,
        user_id=job.user_id,
        source_dataset_id=job.source_dataset_id,
        job_name=job.job_name,
        method=job.method,
        base_model=job.base_model,
        status=job.status,
        dataset_stats=dict(job.dataset_stats or {}),
        config=dict(job.config_json or {}),
        hardware_snapshot=dict(job.hardware_snapshot or {}),
        metrics=dict(job.metrics_json) if job.metrics_json else None,
        error_code=job.error_code,
        error_message=job.error_message,
        started_at=job.started_at,
        completed_at=job.completed_at,
        cancelled_at=job.cancelled_at,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


class TrainingManager:
    """Enforces pre-flight hardware/config/dataset gates before creating or running jobs."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        hardware_probe: BaseHardwareProbe | None = None,
        trainer: BaseFineTuningTrainer | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.hardware_probe = hardware_probe
        self.trainer: BaseFineTuningTrainer = trainer or ExternalGPUTrainerRunner()
        self.job_repo = FineTuningJobRepository(session)
        self.adapter_repo = FineTunedAdapterRepository(session)
        self.dataset_preparer = FineTuningDatasetPreparer(session, settings)

    async def require_owned_job(
        self, job_id: uuid.UUID, current_user: User
    ) -> FineTuningJob:
        job = await self.job_repo.get_by_id(job_id)
        if job is None:
            raise NotFoundError("Fine-tuning job not found.", error_code="JOB_NOT_FOUND")
        if job.user_id != current_user.id:
            raise ForbiddenError(
                "You do not have permission to access this fine-tuning job.",
                error_code="JOB_ACCESS_DENIED",
            )
        return job

    async def list_jobs(self, current_user: User) -> list[FineTuningJobResponse]:
        rows = await self.job_repo.list_for_user(current_user.id)
        return [_to_job_response(row) for row in rows]

    async def get_job(
        self, job_id: uuid.UUID, current_user: User
    ) -> FineTuningJobResponse:
        job = await self.require_owned_job(job_id, current_user)
        return _to_job_response(job)

    async def create_and_start_job(
        self,
        request: CreateFineTuningJobRequest,
        current_user: User,
    ) -> FineTuningJobResponse:
        """Validate dataset, config, and hardware before starting isolated training.

        Never persists a misleading completed/running job when hardware or dependencies
        cannot execute fine-tuning.
        """
        prep_bundle = await self.dataset_preparer.prepare_or_raise_for_training(
            dataset_id=request.dataset_id,
            val_ratio=request.val_ratio,
            seed=request.lora_config.seed,
            current_user=current_user,
        )

        capabilities = evaluate_capabilities(self.settings, probe=self.hardware_probe)
        config_verdict = validate_finetuning_configuration(
            FineTuningConfigValidateRequest(
                method=request.method,
                lora_config=request.lora_config,
                qlora_config=request.qlora_config,
            ),
            capabilities,
        )

        if not config_verdict.compatible_with_current_hardware:
            raise ServiceUnavailableError(
                config_verdict.blocking_reason
                or "Current runtime environment does not meet GPU/dependency requirements for fine-tuning.",
                error_code="TRAINING_HARDWARE_UNAVAILABLE",
            )

        now = datetime.now(timezone.utc)
        job = FineTuningJob(
            user_id=current_user.id,
            source_dataset_id=request.dataset_id,
            job_name=request.job_name,
            method=request.method,
            base_model=request.lora_config.base_model,
            status="queued",
            dataset_stats={
                "total_source_records": prep_bundle.response.total_source_records,
                "eligible_records": prep_bundle.response.eligible_records,
                "excluded_records": prep_bundle.response.excluded_records,
                "duplicates_removed": prep_bundle.response.duplicates_removed,
                "train_count": prep_bundle.response.train_count,
                "val_count": prep_bundle.response.val_count,
                "val_ratio": prep_bundle.response.val_ratio,
                "seed": prep_bundle.response.seed,
            },
            config_json=config_verdict.normalized_config,
            hardware_snapshot={
                "readiness_status": capabilities.readiness_status,
                "cuda_available": capabilities.cuda_available,
                "gpu_name": capabilities.gpu_name,
                "gpu_memory_gb": capabilities.gpu_memory_gb,
            },
            started_at=now,
        )
        self.session.add(job)
        await self.session.flush()

        adapter_id = uuid.uuid4()
        storage_root = self.settings.resolve_project_path(
            self.settings.FINETUNING_ADAPTER_STORAGE_DIR
        )
        output_dir = resolve_user_scoped_dir(
            storage_root, user_id=current_user.id, entity_id=adapter_id
        )
        output_dir.mkdir(parents=True, exist_ok=True)
        storage_key = f"{current_user.id}/{adapter_id}"

        job.status = "running"
        await self.session.commit()
        await self.session.refresh(job)

        try:
            outcome = await anyio.to_thread.run_sync(
                lambda: self.trainer.run_training(
                    job_id=job.id,
                    adapter_id=adapter_id,
                    method=request.method,
                    base_model=request.lora_config.base_model,
                    config=config_verdict.normalized_config,
                    train_examples=prep_bundle.train_examples,
                    val_examples=prep_bundle.val_examples,
                    output_dir=output_dir,
                )
            )
            artifacts_ok = verify_adapter_artifacts_on_disk(
                self.settings,
                user_id=current_user.id,
                adapter_id=adapter_id,
                storage_key=storage_key,
            )
            if not artifacts_ok:
                raise ServiceUnavailableError(
                    "Training finished without producing verified adapter weight artifacts.",
                    error_code="ADAPTER_ARTIFACTS_MISSING",
                )
        except Exception as exc:
            await anyio.to_thread.run_sync(
                lambda: delete_adapter_artifacts_on_disk(
                    self.settings, user_id=current_user.id, adapter_id=adapter_id
                )
            )
            job.status = "failed"
            job.completed_at = datetime.now(timezone.utc)
            job.error_code = (
                exc.error_code if isinstance(exc, AppException) else "TRAINING_EXECUTION_FAILED"
            )
            job.error_message = (
                exc.detail
                if isinstance(exc, AppException)
                else "Fine-tuning execution failed unexpectedly."
            )[:500]
            await self.session.commit()
            if isinstance(exc, AppException):
                raise
            logger.exception("Fine-tuning execution failed for job %s: %s", job.id, exc)
            raise ServiceUnavailableError(
                "Fine-tuning job execution failed.",
                error_code="TRAINING_EXECUTION_FAILED",
            ) from exc

        finished_at = datetime.now(timezone.utc)
        job.status = "completed"
        job.completed_at = finished_at
        job.metrics_json = outcome.metrics

        adapter = FineTunedAdapter(
            id=adapter_id,
            user_id=current_user.id,
            job_id=job.id,
            source_dataset_id=request.dataset_id,
            name=f"{request.job_name} ({request.method.upper()})",
            method=request.method,
            base_model=request.lora_config.base_model,
            status="ready",
            storage_key=storage_key,
            config_json=config_verdict.normalized_config,
            compatibility_json={
                **outcome.compatibility,
                "artifact_verified": True,
                "target_modules": request.lora_config.target_modules,
                "max_seq_length": request.lora_config.max_seq_length,
            },
            training_metrics=outcome.metrics,
            completed_at=finished_at,
        )
        self.session.add(adapter)
        await ActivityService(self.session).record(
            user_id=current_user.id,
            event_type="finetuning_job_completed",
            resource_type="fine_tuning_job",
            resource_id=job.id,
            dedup_key=f"ft:{job.id}",
            metadata={"run_name": request.job_name, "method": request.method},
        )
        await self.session.commit()
        await self.session.refresh(job)

        logger.info(
            "Stage 9 fine-tuning job completed cleanly (job_id=%s, adapter_id=%s, user_id=%s)",
            job.id,
            adapter.id,
            current_user.id,
        )
        return _to_job_response(job)

    async def cancel_job(
        self, job_id: uuid.UUID, current_user: User
    ) -> FineTuningJobResponse:
        """Cancel a queued or running fine-tuning job cleanly."""
        job = await self.require_owned_job(job_id, current_user)
        if job.status not in {"queued", "running"}:
            raise BadRequestError(
                f"Cannot cancel a job in '{job.status}' status.",
                error_code="JOB_NOT_CANCELLABLE",
            )
        now = datetime.now(timezone.utc)
        job.status = "cancelled"
        job.cancelled_at = now
        job.completed_at = now
        await self.session.commit()
        await self.session.refresh(job)
        return _to_job_response(job)
