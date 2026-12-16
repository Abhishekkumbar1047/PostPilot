"""LoRA/QLoRA adapter metadata registry, containment checks, and artifact verification."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.core.logging import get_logger
from app.models.finetuning import FineTunedAdapter
from app.models.user import User
from app.repositories.finetuning_repository import FineTunedAdapterRepository
from app.schemas.finetuning import AdapterDeleteResponse, FineTunedAdapterResponse
from app.services.finetuning.base import resolve_user_scoped_dir

logger = get_logger(__name__)

_WEIGHT_FILENAMES = ("adapter_model.safetensors", "adapter_model.bin")


def verify_adapter_artifacts_on_disk(
    settings: Settings,
    *,
    user_id: uuid.UUID,
    adapter_id: uuid.UUID,
    storage_key: str | None,
) -> bool:
    """Return True ONLY when verified PEFT adapter config and weight files exist cleanly."""
    if not storage_key:
        return False
    expected_key = f"{user_id}/{adapter_id}"
    if storage_key != expected_key:
        return False
    root = settings.resolve_project_path(settings.FINETUNING_ADAPTER_STORAGE_DIR)
    target_dir = resolve_user_scoped_dir(root, user_id=user_id, entity_id=adapter_id)
    if not target_dir.is_dir():
        return False
    config_file = target_dir / "adapter_config.json"
    if not config_file.is_file() or config_file.stat().st_size <= 0:
        return False
    return any(
        (target_dir / fname).is_file() and (target_dir / fname).stat().st_size > 0
        for fname in _WEIGHT_FILENAMES
    )


def delete_adapter_artifacts_on_disk(
    settings: Settings, *, user_id: uuid.UUID, adapter_id: uuid.UUID
) -> bool:
    """Remove adapter directory strictly inside contained storage root."""
    root = settings.resolve_project_path(settings.FINETUNING_ADAPTER_STORAGE_DIR)
    target_dir = resolve_user_scoped_dir(root, user_id=user_id, entity_id=adapter_id)
    if not target_dir.exists():
        return False
    try:
        shutil.rmtree(target_dir, ignore_errors=False)
        parent = target_dir.parent
        if parent.exists() and not any(parent.iterdir()):
            parent.rmdir()
        return True
    except OSError as exc:
        logger.warning("Unable to delete adapter directory for %s: %s", adapter_id, exc)
        return False


def to_adapter_response(adapter: FineTunedAdapter, settings: Settings) -> FineTunedAdapterResponse:
    """Convert ORM row into safe API DTO (never exposes internal storage paths)."""
    verified = (
        adapter.status == "ready"
        and verify_adapter_artifacts_on_disk(
            settings,
            user_id=adapter.user_id,
            adapter_id=adapter.id,
            storage_key=adapter.storage_key,
        )
    )
    return FineTunedAdapterResponse(
        id=adapter.id,
        user_id=adapter.user_id,
        job_id=adapter.job_id,
        source_dataset_id=adapter.source_dataset_id,
        name=adapter.name,
        method=adapter.method,
        base_model=adapter.base_model,
        status=adapter.status,
        artifact_verified=verified,
        config=dict(adapter.config_json or {}),
        compatibility=dict(adapter.compatibility_json or {}),
        training_metrics=dict(adapter.training_metrics) if adapter.training_metrics else None,
        error_message=adapter.error_message,
        completed_at=adapter.completed_at,
        created_at=adapter.created_at,
        updated_at=adapter.updated_at,
    )


class AdapterManager:
    """Manages ownership-checked fine-tuned adapters cleanly without fabricating weights."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.repo = FineTunedAdapterRepository(session)

    async def require_owned_adapter(
        self, adapter_id: uuid.UUID, current_user: User
    ) -> FineTunedAdapter:
        adapter = await self.repo.get_by_id(adapter_id)
        if adapter is None:
            raise NotFoundError(
                "Fine-tuned adapter not found.", error_code="ADAPTER_NOT_FOUND"
            )
        if adapter.user_id != current_user.id:
            raise ForbiddenError(
                "You do not have permission to access this fine-tuned adapter.",
                error_code="ADAPTER_ACCESS_DENIED",
            )
        return adapter

    async def list_adapters(self, current_user: User) -> list[FineTunedAdapterResponse]:
        rows = await self.repo.list_for_user(current_user.id)
        return [to_adapter_response(row, self.settings) for row in rows]

    async def get_adapter(
        self, adapter_id: uuid.UUID, current_user: User
    ) -> FineTunedAdapterResponse:
        adapter = await self.require_owned_adapter(adapter_id, current_user)
        return to_adapter_response(adapter, self.settings)

    async def resolve_ready_adapter_for_generation(
        self, adapter_id: uuid.UUID | None, current_user: User
    ) -> tuple[FineTunedAdapter, Path]:
        """Validate adapter ownership, ready status, and verified disk artifacts before inference."""
        if adapter_id is not None:
            adapter = await self.require_owned_adapter(adapter_id, current_user)
        else:
            ready_list = await self.repo.list_for_user(
                current_user.id, status_filter="ready"
            )
            if not ready_list:
                raise ServiceUnavailableError(
                    "No fine-tuned LoRA adapter is trained and ready on this server. "
                    "Use Standard AI or RAG + Few-Shot mode, or register a trained adapter from an external GPU environment.",
                    error_code="FINE_TUNED_MODEL_UNAVAILABLE",
                )
            adapter = ready_list[0]

        if adapter.status != "ready":
            raise BadRequestError(
                f"Adapter '{adapter.name}' is not ready (status={adapter.status}).",
                error_code="ADAPTER_NOT_READY",
            )
        if not verify_adapter_artifacts_on_disk(
            self.settings,
            user_id=current_user.id,
            adapter_id=adapter.id,
            storage_key=adapter.storage_key,
        ):
            raise ServiceUnavailableError(
                "Adapter weight files are missing or unverified in server storage.",
                error_code="FINE_TUNED_MODEL_UNAVAILABLE",
            )

        root = self.settings.resolve_project_path(self.settings.FINETUNING_ADAPTER_STORAGE_DIR)
        adapter_dir = resolve_user_scoped_dir(root, user_id=current_user.id, entity_id=adapter.id)
        return adapter, adapter_dir

    async def delete_adapter(
        self, adapter_id: uuid.UUID, current_user: User
    ) -> AdapterDeleteResponse:
        adapter = await self.require_owned_adapter(adapter_id, current_user)
        try:
            await self.session.delete(adapter)
            await self.session.commit()
        except Exception as exc:
            await self.session.rollback()
            logger.exception("Failed deleting adapter %s: %s", adapter_id, exc)
            raise ServiceUnavailableError(
                "Fine-tuned adapter record could not be deleted.",
                error_code="ADAPTER_DELETE_ERROR",
            ) from exc

        delete_adapter_artifacts_on_disk(
            self.settings, user_id=current_user.id, adapter_id=adapter_id
        )
        return AdapterDeleteResponse(
            adapter_id=adapter_id,
            deleted=True,
            detail="Fine-tuned adapter metadata and stored artifacts removed cleanly.",
        )
