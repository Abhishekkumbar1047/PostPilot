"""Stage 7 API endpoints for dataset upload, listing, inspection, reprocessing & deletion."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_app_settings, get_current_active_user, get_db
from app.core.config import Settings
from app.models.user import User
from app.schemas.dataset import (
    DatasetDeleteResponse,
    DatasetListResponse,
    DatasetRecordsListResponse,
    DatasetSummaryResponse,
)
from app.services.datasets.dataset_service import DatasetService

router = APIRouter(prefix="/datasets")


@router.post(
    "/upload",
    response_model=DatasetSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and Process Dataset",
    description="Upload a CSV or JSON dataset, clean, deduplicate, normalize, and store owned records.",
)
async def upload_dataset(
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetSummaryResponse:
    """Validate and process an uploaded CSV or JSON dataset."""
    return await DatasetService(db, settings).upload_and_process(
        file, current_user, dataset_name=name
    )


@router.get(
    "",
    response_model=DatasetListResponse,
    summary="List Datasets",
    description="List paginated datasets owned by the authenticated user.",
)
async def list_datasets(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    sort_by: Literal["created_at", "name", "total_records"] = Query(default="created_at"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=120),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetListResponse:
    """Return user-owned datasets with processing reports."""
    return await DatasetService(db, settings).list_datasets(
        current_user,
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_order=sort_order,
        status_filter=status_filter,
        search=search,
    )


@router.get(
    "/{dataset_id}",
    response_model=DatasetSummaryResponse,
    summary="Get Dataset Details",
    description="Retrieve dataset processing summary, metadata, and statistics.",
)
async def get_dataset_details(
    dataset_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetSummaryResponse:
    """Return processing report for an owned dataset."""
    return await DatasetService(db, settings).get_dataset(dataset_id, current_user)


@router.get(
    "/{dataset_id}/records",
    response_model=DatasetRecordsListResponse,
    summary="List Dataset Records",
    description="Return paginated cleaned & normalized records for an owned dataset.",
)
async def get_dataset_records(
    dataset_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetRecordsListResponse:
    """Return normalized records belonging strictly to the authenticated user."""
    return await DatasetService(db, settings).get_dataset_records(
        dataset_id, current_user, page=page, page_size=page_size
    )


@router.post(
    "/{dataset_id}/reprocess",
    response_model=DatasetSummaryResponse,
    summary="Reprocess Dataset",
    description="Re-run the Stage 7 pipeline on an owned dataset using its safely retained source file.",
)
async def reprocess_dataset(
    dataset_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetSummaryResponse:
    """Reprocess an owned dataset cleanly without duplicating records."""
    return await DatasetService(db, settings).reprocess_dataset(dataset_id, current_user)


@router.delete(
    "/{dataset_id}",
    response_model=DatasetDeleteResponse,
    summary="Delete Dataset",
    description="Delete an owned dataset, cascading records, and remove retained storage artifacts.",
)
async def delete_dataset(
    dataset_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetDeleteResponse:
    """Delete an owned dataset cleanly."""
    return await DatasetService(db, settings).delete_dataset(dataset_id, current_user)
