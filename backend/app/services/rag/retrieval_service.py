"""Semantic retrieval orchestration over user-owned FAISS dataset indexes."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass

import anyio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import BadRequestError
from app.models.dataset_index import DatasetIndex
from app.models.user import User
from app.repositories.rag_repository import DatasetIndexRepository
from app.schemas.rag import (
    RAGRetrieveRequest,
    RAGRetrieveResponse,
    RetrievalSummaryResponse,
    RetrievedExampleProvenance,
)
from app.services.rag.context_builder import build_rag_context_block, sanitize_reference_text
from app.services.rag.embedding_service import (
    BaseEmbeddingService,
    SentenceTransformerEmbeddingService,
    build_query_text,
)
from app.services.rag.few_shot_selector import SelectedExemplar, select_few_shot_exemplars
from app.services.rag.index_manager import DatasetIndexManager
from app.services.rag.relevance_filter import HydratedCandidate, filter_relevant_candidates
from app.services.rag.vector_store import FaissVectorStore


@dataclass(slots=True)
class RetrievalPipelineResult:
    """Internal result pairing sanitized RAG context string with structured provenance."""

    summary: RetrievalSummaryResponse
    examples: list[RetrievedExampleProvenance]
    context_text: str | None


class RetrievalService:
    """Executes query embedding, FAISS vector lookup, filtering, and few-shot selection."""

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
        self.index_repo = DatasetIndexRepository(session)
        self.index_manager = DatasetIndexManager(
            session,
            settings,
            embedding_service=self.embedding_service,
        )

    async def _resolve_target_indexes(
        self,
        current_user: User,
        requested_dataset_ids: list[uuid.UUID] | None,
    ) -> list[DatasetIndex]:
        """Resolve authorized indexed datasets; reject missing/unowned/unindexed targets."""
        if requested_dataset_ids:
            deduped_ids = list(dict.fromkeys(requested_dataset_ids))
            resolved: list[DatasetIndex] = []
            for ds_id in deduped_ids:
                await self.index_manager.require_owned_dataset(ds_id, current_user)
                idx_row = await self.index_repo.get_by_dataset_id(ds_id)
                if idx_row is None or idx_row.status != "indexed" or idx_row.vector_count <= 0:
                    raise BadRequestError(
                        "Selected dataset does not have a built semantic index yet; build its index first.",
                        error_code="RAG_DATASET_NOT_INDEXED",
                    )
                resolved.append(idx_row)
            return resolved

        user_indexes = await self.index_repo.list_for_user(
            current_user.id, status_filter="indexed"
        )
        ready = [row for row in user_indexes if row.vector_count > 0]
        if not ready:
            raise BadRequestError(
                "No indexed datasets are available for RAG generation. Index a dataset first or switch to standard mode.",
                error_code="RAG_NO_INDEXED_DATASETS",
            )
        return ready

    async def retrieve_examples(
        self,
        request: RAGRetrieveRequest,
        current_user: User,
    ) -> RetrievalPipelineResult:
        """Run full RAG retrieval pipeline over the caller's authorized FAISS indexes."""
        started = time.perf_counter()

        top_k = request.top_k if request.top_k is not None else self.settings.RETRIEVAL_TOP_K
        threshold = (
            request.similarity_threshold
            if request.similarity_threshold is not None
            else self.settings.RAG_SIMILARITY_THRESHOLD
        )
        max_examples = (
            request.max_examples
            if request.max_examples is not None
            else min(top_k, self.settings.RAG_MAX_EXEMPLARS)
        )

        target_indexes = await self._resolve_target_indexes(current_user, request.dataset_ids)
        query_text = build_query_text(
            topic=request.topic,
            target_audience=request.target_audience,
            tone=request.tone,
            post_format=request.post_format,
            description=request.description,
            keywords=request.keywords,
        )

        bundles = []
        for idx_row in target_indexes:
            bundle = await self.index_manager.load_bundle_for_search(
                idx_row.dataset_id, current_user
            )
            bundles.append(bundle)

        query_vec = await anyio.to_thread.run_sync(
            self.embedding_service.embed_query, query_text
        )
        actual_query_dim = int(query_vec.shape[1])

        raw_hits = []
        for bundle in bundles:
            if bundle.embedding_dimension != actual_query_dim:
                raise BadRequestError(
                    "Indexed dataset vector dimension does not match the active embedding model; rebuild the index.",
                    error_code="RAG_INDEX_DIMENSION_MISMATCH",
                )
            hits = await anyio.to_thread.run_sync(
                lambda b=bundle: FaissVectorStore.search(
                    b,
                    query_vector=query_vec,
                    top_k=max(top_k, max_examples),
                )
            )
            raw_hits.extend(hits)

        record_ids = list({hit.mapping.record_id for hit in raw_hits})
        hydrated_map = await self.index_repo.fetch_records_and_dataset_names(
            record_ids, user_id=current_user.id
        )

        candidates: list[HydratedCandidate] = []
        for hit in raw_hits:
            record_pair = hydrated_map.get(hit.mapping.record_id)
            if record_pair is None:
                continue
            record_obj, dataset_name = record_pair
            candidates.append(
                HydratedCandidate(
                    record=record_obj,
                    dataset_name=dataset_name,
                    similarity_score=hit.similarity_score,
                    source_row_number=hit.mapping.source_row_number,
                )
            )

        filtered = filter_relevant_candidates(candidates, similarity_threshold=threshold)
        selected = select_few_shot_exemplars(
            filtered,
            topic=request.topic,
            target_audience=request.target_audience,
            tone=request.tone,
            max_examples=max_examples,
        )
        context_text, included = build_rag_context_block(
            selected, max_context_chars=self.settings.RAG_MAX_CONTEXT_CHARS
        )

        provenance_items = [self._to_provenance_item(item) for item in included]
        latency_ms = max(0, int((time.perf_counter() - started) * 1000))

        summary = RetrievalSummaryResponse(
            query_text=query_text,
            embedding_model=self.embedding_service.model_name,
            embedding_dimension=actual_query_dim,
            similarity_metric="cosine",
            similarity_threshold=round(float(threshold), 4),
            top_k=top_k,
            searched_dataset_ids=[idx.dataset_id for idx in target_indexes],
            candidate_count=len(candidates),
            filtered_count=len(filtered),
            selected_count=len(provenance_items),
            context_char_count=len(context_text or ""),
            retrieval_latency_ms=latency_ms,
            status="success" if provenance_items else "no_relevant_examples",
        )
        return RetrievalPipelineResult(
            summary=summary,
            examples=provenance_items,
            context_text=context_text,
        )

    async def preview_retrieval(
        self, request: RAGRetrieveRequest, current_user: User
    ) -> RAGRetrieveResponse:
        """Execute semantic retrieval preview without running an external LLM call."""
        result = await self.retrieve_examples(request, current_user)
        return RAGRetrieveResponse(
            summary=result.summary,
            examples=result.examples,
            context_preview=result.context_text,
        )

    @staticmethod
    def _to_provenance_item(item: SelectedExemplar) -> RetrievedExampleProvenance:
        rec = item.candidate.record
        excerpt = sanitize_reference_text(rec.content, max_chars=240)
        return RetrievedExampleProvenance(
            record_id=rec.id,
            dataset_id=rec.dataset_id,
            dataset_name=item.candidate.dataset_name,
            source_row_number=item.candidate.source_row_number,
            rank_position=item.rank_position,
            similarity_score=item.similarity_score,
            combined_score=item.combined_score,
            topic=rec.topic,
            tone=rec.tone,
            audience=rec.audience,
            hashtags=list(rec.hashtags or []),
            engagement=rec.engagement,
            excerpt=excerpt,
            content=rec.content,
        )
