"""Stage 7 dataset pipeline orchestrator: validation, processing, storage & persistence."""

from __future__ import annotations

import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.core.logging import get_logger
from app.models.dataset import Dataset, DatasetRecord
from app.models.user import User
from app.repositories.dataset_repository import DatasetRepository
from app.repositories.rag_repository import DatasetIndexRepository
from app.services.activity_service import ActivityService
from app.schemas.dataset import (
    DatasetDeleteResponse,
    DatasetListResponse,
    DatasetRecordResponse,
    DatasetRecordsListResponse,
    DatasetSummaryResponse,
)
from app.services.datasets.base import (
    DatasetPayloadTooLargeError,
    DatasetValidationError,
    NormalizedRecord,
    ProcessedDatasetResult,
    RowIssue,
)
from app.services.datasets.cleaning import clean_record
from app.services.datasets.csv_processor import parse_csv_bytes
from app.services.datasets.deduplication import deduplicate_records
from app.services.datasets.json_processor import parse_json_bytes
from app.services.datasets.metadata import generate_dataset_metadata
from app.services.datasets.normalization import normalize_record
from app.services.rag.vector_store import delete_dataset_index_artifacts

logger = get_logger(__name__)

_ALLOWED_EXTENSIONS = {".csv": "csv", ".json": "json"}
_ALLOWED_MIME_TYPES = {
    "",
    "text/csv",
    "application/csv",
    "application/vnd.ms-excel",
    "text/plain",
    "application/json",
    "text/json",
}
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")


def _sanitize_original_filename(raw_filename: str | None) -> str:
    """Strip directory components and control characters; never trust client paths."""
    base = Path(raw_filename or "").name.replace("\x00", "").strip()
    if not base or base in {".", ".."}:
        raise DatasetValidationError(
            "Uploaded file must include a valid filename.", error_code="INVALID_FILENAME"
        )
    if "/" in base or "\\" in base:
        raise DatasetValidationError(
            "Invalid path characters in uploaded filename.", error_code="INVALID_FILENAME"
        )
    return base[:255]


def _resolve_file_format(filename: str, content_type: str | None) -> Literal["csv", "json"]:
    ext = Path(filename).suffix.lower()
    if ext not in _ALLOWED_EXTENSIONS:
        raise DatasetValidationError(
            "Unsupported dataset format. Only .csv and .json files are accepted.",
            error_code="UNSUPPORTED_FILE_FORMAT",
        )
    mime = (content_type or "").split(";")[0].strip().lower()
    if mime and mime not in _ALLOWED_MIME_TYPES:
        raise DatasetValidationError(
            f"Unsupported MIME content type '{mime}'.",
            error_code="UNSUPPORTED_MIME_TYPE",
        )
    return _ALLOWED_EXTENSIONS[ext]  # type: ignore[return-value]


def _resolve_dataset_name(requested_name: str | None, original_filename: str) -> str:
    candidate = (requested_name or "").strip() or Path(original_filename).stem
    cleaned = _SAFE_NAME_RE.sub(" ", candidate).strip()
    return (cleaned or "Uploaded Dataset")[:200]


def _to_summary_response(dataset: Dataset) -> DatasetSummaryResponse:
    return DatasetSummaryResponse(
        id=dataset.id,
        user_id=dataset.user_id,
        name=dataset.name,
        original_filename=dataset.original_filename,
        file_format=dataset.file_format,
        file_size=dataset.file_size,
        status=dataset.status,
        total_records=dataset.total_records,
        valid_records=dataset.valid_records,
        invalid_records=dataset.invalid_records,
        duplicate_records=dataset.duplicate_records,
        processed_records=dataset.processed_records,
        batch_size=dataset.batch_size,
        processing_duration_ms=dataset.processing_duration_ms,
        can_reprocess=bool(dataset.storage_filename),
        metadata=dict(dataset.metadata_json or {}),
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
    )


def run_processing_pipeline(
    raw_bytes: bytes,
    *,
    file_format: Literal["csv", "json"],
    max_records: int,
    duplicate_strategy: str,
) -> ProcessedDatasetResult:
    """Execute full Stage 7 processing pipeline cleanly without side effects."""
    started = time.perf_counter()

    parsed = (
        parse_csv_bytes(raw_bytes, max_records=max_records)
        if file_format == "csv"
        else parse_json_bytes(raw_bytes, max_records=max_records)
    )

    cleaning_ops_counts: dict[str, int] = {}
    all_issues: list[RowIssue] = list(parsed.parse_warnings)
    normalized_columns_seen: set[str] = set()
    valid_list: list[NormalizedRecord] = []
    invalid_records = 0

    for raw_rec in parsed.records:
        cleaned = clean_record(raw_rec)
        norm, row_issues, cols_used = normalize_record(cleaned)

        for op in cleaned.cleaning_ops:
            cleaning_ops_counts[op] = cleaning_ops_counts.get(op, 0) + 1

        all_issues.extend(row_issues)
        normalized_columns_seen.update(cols_used)
        if norm is None:
            invalid_records += 1
        else:
            valid_list.append(norm)

    accepted, duplicate_groups, dup_issues = deduplicate_records(
        valid_list, strategy=duplicate_strategy
    )
    all_issues.extend(dup_issues)

    total_records = len(parsed.records)
    valid_records = len(valid_list)
    duplicate_records = valid_records - len(accepted)
    processed_records = len(accepted)
    duration_ms = max(1, int((time.perf_counter() - started) * 1000))

    metadata_json = generate_dataset_metadata(
        available_columns=parsed.available_columns,
        normalized_columns=normalized_columns_seen,
        cleaning_ops_counts=cleaning_ops_counts,
        accepted_records=accepted,
        duplicate_groups=duplicate_groups,
        issues=all_issues,
        total_records=total_records,
        valid_records=valid_records,
        invalid_records=invalid_records,
        duplicate_records=duplicate_records,
        duration_ms=duration_ms,
        processed_at_iso=datetime.now(timezone.utc).isoformat(),
    )

    warning_count = sum(1 for item in all_issues if item.level == "warning")
    if processed_records == 0:
        status: Literal["completed", "partial_success", "failed"] = "failed"
    elif invalid_records > 0 or duplicate_records > 0 or warning_count > 0:
        status = "partial_success"
    else:
        status = "completed"

    return ProcessedDatasetResult(
        file_format=file_format,
        status=status,
        total_records=total_records,
        valid_records=valid_records,
        invalid_records=invalid_records,
        duplicate_records=duplicate_records,
        processed_records=processed_records,
        accepted_records=accepted,
        duplicate_groups=duplicate_groups,
        issues=all_issues,
        metadata_json=metadata_json,
        duration_ms=duration_ms,
    )


class DatasetService:
    """Orchestrates secure uploads, storage lifecycle, batch persistence & ownership."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.repo = DatasetRepository(session)

    def _storage_root(self) -> Path:
        root = self.settings.resolve_project_path(self.settings.DATASET_STORAGE_DIR)
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _safe_storage_path(self, storage_filename: str) -> Path:
        root = self._storage_root().resolve()
        candidate = (root / storage_filename).resolve()
        if not candidate.is_relative_to(root):
            raise DatasetValidationError(
                "Invalid dataset storage reference.", error_code="INVALID_STORAGE_PATH"
            )
        return candidate

    async def _read_bounded_upload(self, upload_file: UploadFile) -> bytes:
        max_bytes = self.settings.DATASET_MAX_UPLOAD_BYTES
        chunks: list[bytes] = []
        total = 0
        chunk_size = 64 * 1024

        while True:
            chunk = await upload_file.read(chunk_size)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise DatasetPayloadTooLargeError(
                    f"Uploaded file exceeds maximum allowed size of {max_bytes} bytes.",
                    error_code="DATASET_FILE_TOO_LARGE",
                )
            chunks.append(chunk)

        if total == 0:
            raise DatasetValidationError(
                "Uploaded file is empty.", error_code="EMPTY_DATASET_FILE"
            )
        return b"".join(chunks)

    def _build_orm_records(
        self,
        *,
        dataset_id: uuid.UUID,
        user_id: uuid.UUID,
        accepted: list[NormalizedRecord],
    ) -> list[DatasetRecord]:
        return [
            DatasetRecord(
                dataset_id=dataset_id,
                user_id=user_id,
                content=rec.content,
                original_content=rec.original_content,
                content_hash=rec.content_hash,
                title=rec.title,
                hashtags=rec.hashtags,
                topic=rec.topic,
                tone=rec.tone,
                audience=rec.audience,
                engagement=rec.engagement,
                likes=rec.likes,
                comments=rec.comments,
                shares=rec.shares,
                record_created_at=rec.record_created_at,
                source_row_number=rec.source_row_number,
                extra_fields=rec.extra_fields,
            )
            for rec in accepted
        ]

    async def upload_and_process(
        self,
        upload_file: UploadFile,
        current_user: User,
        *,
        dataset_name: str | None = None,
    ) -> DatasetSummaryResponse:
        """Validate, process, safely retain source copy, and persist dataset + records."""
        original_filename = _sanitize_original_filename(upload_file.filename)
        file_format = _resolve_file_format(original_filename, upload_file.content_type)
        raw_bytes = await self._read_bounded_upload(upload_file)

        result = run_processing_pipeline(
            raw_bytes,
            file_format=file_format,
            max_records=self.settings.DATASET_MAX_RECORDS,
            duplicate_strategy=self.settings.DATASET_DUPLICATE_STRATEGY,
        )

        dataset_id = uuid.uuid4()
        storage_filename = f"{dataset_id.hex}.{file_format}"
        storage_path = self._safe_storage_path(storage_filename)
        resolved_name = _resolve_dataset_name(dataset_name, original_filename)

        storage_path.write_bytes(raw_bytes)

        dataset = Dataset(
            id=dataset_id,
            user_id=current_user.id,
            name=resolved_name,
            original_filename=original_filename,
            storage_filename=storage_filename,
            file_format=file_format,
            file_size=len(raw_bytes),
            status=result.status,
            total_records=result.total_records,
            valid_records=result.valid_records,
            invalid_records=result.invalid_records,
            duplicate_records=result.duplicate_records,
            processed_records=result.processed_records,
            batch_size=self.settings.DATASET_BATCH_SIZE,
            processing_duration_ms=result.duration_ms,
            metadata_json=result.metadata_json,
        )

        orm_records = self._build_orm_records(
            dataset_id=dataset_id,
            user_id=current_user.id,
            accepted=result.accepted_records,
        )

        try:
            self.session.add(dataset)
            await self.session.flush()
            await self.repo.replace_records_in_batches(
                dataset_id,
                orm_records,
                batch_size=self.settings.DATASET_BATCH_SIZE,
            )
            await ActivityService(self.session).record(
                user_id=current_user.id,
                event_type="dataset_uploaded",
                resource_type="dataset",
                resource_id=dataset_id,
                dedup_key=f"ds:{dataset_id}",
                metadata={"dataset_name": resolved_name, "status": result.status},
            )
            await self.session.commit()
            await self.session.refresh(dataset)
        except Exception as exc:
            await self.session.rollback()
            if storage_path.exists():
                storage_path.unlink(missing_ok=True)
            logger.exception("Dataset persistence failed: %s", exc)
            raise ServiceUnavailableError(
                "Processed dataset could not be persisted to the database.",
                error_code="DATASET_PERSISTENCE_ERROR",
            ) from exc

        logger.info(
            "Dataset processed (user_id=%s, dataset_id=%s, format=%s, total=%d, accepted=%d)",
            current_user.id,
            dataset.id,
            dataset.file_format,
            dataset.total_records,
            dataset.processed_records,
        )
        return _to_summary_response(dataset)

    async def _require_owned_dataset(
        self, dataset_id: uuid.UUID, current_user: User
    ) -> Dataset:
        dataset = await self.repo.get_by_id_raw(dataset_id)
        if dataset is None:
            raise NotFoundError("Dataset not found.", error_code="DATASET_NOT_FOUND")
        if dataset.user_id != current_user.id:
            raise ForbiddenError(
                "You do not have permission to access this dataset.",
                error_code="DATASET_ACCESS_DENIED",
            )
        return dataset

    async def list_datasets(
        self,
        current_user: User,
        *,
        page: int = 1,
        page_size: int = 20,
        sort_by: Literal["created_at", "name", "total_records"] = "created_at",
        sort_order: Literal["asc", "desc"] = "desc",
        status_filter: str | None = None,
        search: str | None = None,
    ) -> DatasetListResponse:
        rows, total = await self.repo.list_for_user(
            current_user.id,
            page=page,
            page_size=page_size,
            sort_by=sort_by,
            sort_order=sort_order,
            status_filter=status_filter,
            search=search,
        )
        return DatasetListResponse(
            items=[_to_summary_response(row) for row in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def get_dataset(
        self, dataset_id: uuid.UUID, current_user: User
    ) -> DatasetSummaryResponse:
        dataset = await self._require_owned_dataset(dataset_id, current_user)
        return _to_summary_response(dataset)

    async def get_dataset_records(
        self,
        dataset_id: uuid.UUID,
        current_user: User,
        *,
        page: int = 1,
        page_size: int = 25,
    ) -> DatasetRecordsListResponse:
        await self._require_owned_dataset(dataset_id, current_user)
        rows, total = await self.repo.list_records_for_dataset(
            dataset_id, current_user.id, page=page, page_size=page_size
        )
        return DatasetRecordsListResponse(
            dataset_id=dataset_id,
            items=[DatasetRecordResponse.model_validate(row) for row in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def reprocess_dataset(
        self, dataset_id: uuid.UUID, current_user: User
    ) -> DatasetSummaryResponse:
        dataset = await self._require_owned_dataset(dataset_id, current_user)
        if not dataset.storage_filename:
            raise BadRequestError(
                "Original source file is unavailable for reprocessing.",
                error_code="REPROCESS_SOURCE_UNAVAILABLE",
            )
        storage_path = self._safe_storage_path(dataset.storage_filename)
        if not storage_path.is_file():
            raise NotFoundError(
                "Retained source dataset file was not found on server storage.",
                error_code="REPROCESS_SOURCE_NOT_FOUND",
            )

        raw_bytes = storage_path.read_bytes()
        file_format: Literal["csv", "json"] = (
            "json" if dataset.file_format == "json" else "csv"
        )
        result = run_processing_pipeline(
            raw_bytes,
            file_format=file_format,
            max_records=self.settings.DATASET_MAX_RECORDS,
            duplicate_strategy=self.settings.DATASET_DUPLICATE_STRATEGY,
        )

        orm_records = self._build_orm_records(
            dataset_id=dataset.id,
            user_id=current_user.id,
            accepted=result.accepted_records,
        )

        dataset.status = result.status
        dataset.total_records = result.total_records
        dataset.valid_records = result.valid_records
        dataset.invalid_records = result.invalid_records
        dataset.duplicate_records = result.duplicate_records
        dataset.processed_records = result.processed_records
        dataset.batch_size = self.settings.DATASET_BATCH_SIZE
        dataset.processing_duration_ms = result.duration_ms
        dataset.metadata_json = result.metadata_json

        try:
            await self.repo.replace_records_in_batches(
                dataset.id,
                orm_records,
                batch_size=self.settings.DATASET_BATCH_SIZE,
            )
            existing_index = await DatasetIndexRepository(self.session).get_by_dataset_id(
                dataset.id
            )
            if existing_index is not None:
                await self.session.delete(existing_index)
            await self.session.commit()
            await self.session.refresh(dataset)
        except Exception as exc:
            await self.session.rollback()
            logger.exception("Dataset reprocess persistence failed: %s", exc)
            raise ServiceUnavailableError(
                "Reprocessed dataset could not be persisted.",
                error_code="DATASET_PERSISTENCE_ERROR",
            ) from exc

        delete_dataset_index_artifacts(
            self.settings, user_id=current_user.id, dataset_id=dataset.id
        )
        return _to_summary_response(dataset)

    async def delete_dataset(
        self, dataset_id: uuid.UUID, current_user: User
    ) -> DatasetDeleteResponse:
        dataset = await self._require_owned_dataset(dataset_id, current_user)
        storage_filename = dataset.storage_filename

        try:
            await self.session.delete(dataset)
            await self.session.commit()
        except Exception as exc:
            await self.session.rollback()
            logger.exception("Failed deleting dataset %s: %s", dataset_id, exc)
            raise ServiceUnavailableError(
                "Dataset could not be deleted.",
                error_code="DATASET_DELETE_ERROR",
            ) from exc

        delete_dataset_index_artifacts(
            self.settings, user_id=current_user.id, dataset_id=dataset_id
        )
        if storage_filename:
            try:
                storage_path = self._safe_storage_path(storage_filename)
                storage_path.unlink(missing_ok=True)
            except OSError:
                logger.warning("Unable to delete dataset file artifact for %s", dataset_id)

        return DatasetDeleteResponse(detail="Dataset deleted successfully.")
