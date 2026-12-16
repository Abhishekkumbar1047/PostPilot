"""Facade service coordinating Stage 8 indexing and RAG context preparation for AI generation."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import BadRequestError
from app.models.user import User
from app.schemas.generation import GeneratePostRequest
from app.schemas.rag import (
    DatasetIndexDeleteResponse,
    DatasetIndexResponse,
    RAGRetrieveRequest,
    RAGRetrieveResponse,
)
from app.services.rag.embedding_service import BaseEmbeddingService, SentenceTransformerEmbeddingService
from app.services.rag.index_manager import DatasetIndexManager
from app.services.rag.retrieval_service import RetrievalPipelineResult, RetrievalService


class RAGService:
    """High-level Stage 8 service used by `/api/v1/rag/*` and GenerationService."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        embedding_service: BaseEmbeddingService | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.embedding_service: BaseEmbeddingService = (
            embedding_service or SentenceTransformerEmbeddingService(settings)
        )
        self.index_manager = DatasetIndexManager(
            session,
            settings,
            embedding_service=self.embedding_service,
        )
        self.retrieval_service = RetrievalService(
            session,
            settings,
            embedding_service=self.embedding_service,
        )

    async def build_dataset_index(
        self, dataset_id: uuid.UUID, current_user: User
    ) -> DatasetIndexResponse:
        return await self.index_manager.build_index(dataset_id, current_user)

    async def get_dataset_index_status(
        self, dataset_id: uuid.UUID, current_user: User
    ) -> DatasetIndexResponse:
        return await self.index_manager.get_status(dataset_id, current_user)

    async def delete_dataset_index(
        self, dataset_id: uuid.UUID, current_user: User
    ) -> DatasetIndexDeleteResponse:
        return await self.index_manager.delete_index(dataset_id, current_user)

    async def retrieve_preview(
        self, request: RAGRetrieveRequest, current_user: User
    ) -> RAGRetrieveResponse:
        return await self.retrieval_service.preview_retrieval(request, current_user)

    async def prepare_generation_context(
        self,
        payload: GeneratePostRequest,
        current_user: User,
    ) -> RetrievalPipelineResult:
        """Retrieve relevant exemplars strictly required for `rag_few_shot` generation.

        Never silently falls back to standard generation or random records if zero relevant
        examples meet the similarity threshold.
        """
        retrieve_req = RAGRetrieveRequest(
            topic=payload.topic,
            description=payload.description,
            target_audience=payload.target_audience,
            tone=payload.tone,
            post_format=payload.post_format,
            keywords=payload.keywords,
            dataset_ids=payload.dataset_ids,
            top_k=payload.retrieval_top_k,
            similarity_threshold=payload.similarity_threshold,
            max_examples=min(
                payload.retrieval_top_k or self.settings.RETRIEVAL_TOP_K,
                self.settings.RAG_MAX_EXEMPLARS,
            ),
        )
        outcome = await self.retrieval_service.retrieve_examples(retrieve_req, current_user)
        if not outcome.examples or not outcome.context_text:
            raise BadRequestError(
                "No relevant examples met the similarity threshold in the selected indexed datasets. "
                "Lower the similarity threshold, index a closer dataset, or switch to standard mode.",
                error_code="RAG_NO_RELEVANT_EXAMPLES",
            )
        return outcome
