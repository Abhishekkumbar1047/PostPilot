"""Stage 8 API endpoints for FAISS dataset indexing and semantic retrieval."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_app_settings,
    get_current_active_user,
    get_db,
    get_embedding_service,
)
from app.core.config import Settings
from app.models.user import User
from app.schemas.rag import (
    DatasetIndexDeleteResponse,
    DatasetIndexResponse,
    RAGRetrieveRequest,
    RAGRetrieveResponse,
)
from app.services.rag.embedding_service import BaseEmbeddingService
from app.services.rag.rag_service import RAGService

router = APIRouter(prefix="/rag")


@router.get(
    "/indexes",
    response_model=list[DatasetIndexResponse],
    summary="List User Dataset Indexes",
    description="Return FAISS semantic index statuses for datasets owned by the authenticated user.",
)
async def list_dataset_indexes(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    embedding_service: BaseEmbeddingService = Depends(get_embedding_service),
) -> list[DatasetIndexResponse]:
    """List semantic index statuses strictly scoped to the caller."""
    return await RAGService(
        db, settings, embedding_service=embedding_service
    ).index_manager.list_user_indexes(current_user)


@router.post(
    "/datasets/{dataset_id}/index",
    response_model=DatasetIndexResponse,
    status_code=status.HTTP_200_OK,
    summary="Build or Rebuild Dataset FAISS Index",
    description="Generate Sentence Transformer embeddings and persist a CPU FAISS index for an owned dataset.",
)
async def build_dataset_index(
    dataset_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    embedding_service: BaseEmbeddingService = Depends(get_embedding_service),
) -> DatasetIndexResponse:
    """Build or rebuild the semantic FAISS index for an owned dataset."""
    return await RAGService(
        db, settings, embedding_service=embedding_service
    ).build_dataset_index(dataset_id, current_user)


@router.get(
    "/datasets/{dataset_id}/index",
    response_model=DatasetIndexResponse,
    summary="Get Dataset Index Status",
    description="Inspect FAISS indexing status, embedding model, dimension, and vector count for an owned dataset.",
)
async def get_dataset_index_status(
    dataset_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    embedding_service: BaseEmbeddingService = Depends(get_embedding_service),
) -> DatasetIndexResponse:
    """Fetch FAISS index status for an owned dataset."""
    return await RAGService(
        db, settings, embedding_service=embedding_service
    ).get_dataset_index_status(dataset_id, current_user)


@router.delete(
    "/datasets/{dataset_id}/index",
    response_model=DatasetIndexDeleteResponse,
    summary="Delete Dataset FAISS Index",
    description="Remove stored FAISS index artifacts and metadata for an owned dataset.",
)
async def delete_dataset_index(
    dataset_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    embedding_service: BaseEmbeddingService = Depends(get_embedding_service),
) -> DatasetIndexDeleteResponse:
    """Remove FAISS index artifacts and metadata for an owned dataset."""
    return await RAGService(
        db, settings, embedding_service=embedding_service
    ).delete_dataset_index(dataset_id, current_user)


@router.post(
    "/retrieve",
    response_model=RAGRetrieveResponse,
    summary="Retrieve Relevant Few-Shot Examples",
    description="Embed a topic query and retrieve relevant filtered exemplars from owned FAISS dataset indexes.",
)
async def retrieve_examples(
    payload: RAGRetrieveRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    embedding_service: BaseEmbeddingService = Depends(get_embedding_service),
) -> RAGRetrieveResponse:
    """Execute Stage 8 semantic retrieval and few-shot ranking preview."""
    return await RAGService(
        db, settings, embedding_service=embedding_service
    ).retrieve_preview(payload, current_user)
