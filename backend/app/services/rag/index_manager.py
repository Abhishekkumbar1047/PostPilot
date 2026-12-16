"""Manages per-dataset FAISS index builds, rebuilds, status queries, and cleanup."""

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
from app.models.dataset import Dataset
from app.models.dataset_index import DatasetIndex
from app.models.user import User
from app.repositories.dataset_repository import DatasetRepository
from app.repositories.rag_repository import DatasetIndexRepository
from app.schemas.rag import DatasetIndexDeleteResponse, DatasetIndexResponse
from app.services.rag.embedding_service import (
    BaseEmbeddingService,
    SentenceTransformerEmbeddingService,
    build_record_embedding_text,
)
from app.services.rag.vector_store import (
    FaissIndexBundle,
    FaissVectorStore,
    VectorRecordMapping,
    build_storage_key,
    delete_dataset_index_artifacts,
)

logger = get_logger(__name__)


def _to_index_response(
    *,
    dataset_id: uuid.UUID,
    row: DatasetIndex | None,
    settings: Settings,
) -> DatasetIndexResponse:
    if row is None:
        return DatasetIndexResponse(
            dataset_id=dataset_id,
            status="not_indexed",
            embedding_model=settings.EMBEDDING_MODEL_NAME,
            embedding_dimension=settings.RAG_EMBEDDING_DIMENSION,
            vector_count=0,
            indexed_records=0,
            skipped_records=0,
            similarity_metric="cosine",
            index_type="IndexFlatIP",
            last_indexed_at=None,
            last_error=None,
            created_at=None,
            updated_at=None,
        )

    meta = row.index_metadata or {}
    return DatasetIndexResponse(
        dataset_id=row.dataset_id,
        status=row.status,
        embedding_model=row.embedding_model,
        embedding_dimension=row.embedding_dimension,
        vector_count=row.vector_count,
        indexed_records=row.indexed_records,
        skipped_records=row.skipped_records,
        similarity_metric=str(meta.get("similarity_metric", "cosine")),
        index_type=str(meta.get("index_type", "IndexFlatIP")),
        last_indexed_at=row.last_indexed_at,
        last_error=row.last_error,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class DatasetIndexManager:
    """Orchestrates ownership-checked FAISS indexing over processed Stage 7 DatasetRecords."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        embedding_service: BaseEmbeddingService | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.dataset_repo = DatasetRepository(session)
        self.index_repo = DatasetIndexRepository(session)
        self.embedding_service: BaseEmbeddingService = (
            embedding_service or SentenceTransformerEmbeddingService(settings)
        )

    async def require_owned_dataset(
        self, dataset_id: uuid.UUID, current_user: User
    ) -> Dataset:
        """Verify dataset existence (`404`) and strict ownership (`403`)."""
        dataset = await self.dataset_repo.get_by_id_raw(dataset_id)
        if dataset is None:
            raise NotFoundError("Dataset not found.", error_code="DATASET_NOT_FOUND")
        if dataset.user_id != current_user.id:
            raise ForbiddenError(
                "You do not have permission to access this dataset.",
                error_code="DATASET_ACCESS_DENIED",
            )
        return dataset

    async def get_status(
        self, dataset_id: uuid.UUID, current_user: User
    ) -> DatasetIndexResponse:
        """Return current FAISS index status for an owned dataset."""
        await self.require_owned_dataset(dataset_id, current_user)
        row = await self.index_repo.get_by_dataset_id(dataset_id)
        return _to_index_response(dataset_id=dataset_id, row=row, settings=self.settings)

    async def list_user_indexes(
        self, current_user: User, *, status_filter: str | None = None
    ) -> list[DatasetIndexResponse]:
        """Return index status records owned strictly by the authenticated user."""
        rows = await self.index_repo.list_for_user(
            current_user.id, status_filter=status_filter
        )
        return [
            _to_index_response(dataset_id=row.dataset_id, row=row, settings=self.settings)
            for row in rows
        ]

    async def build_index(
        self, dataset_id: uuid.UUID, current_user: User
    ) -> DatasetIndexResponse:
        """Embed all valid DatasetRecords for `dataset_id` and save a CPU FAISS index."""
        await self.require_owned_dataset(dataset_id, current_user)
        records = await self.index_repo.list_records_for_dataset(dataset_id, current_user.id)

        texts_to_embed: list[str] = []
        mappings: list[VectorRecordMapping] = []
        skipped_records = 0

        for record in records:
            text_repr = build_record_embedding_text(record)
            if not text_repr:
                skipped_records += 1
                continue
            mappings.append(
                VectorRecordMapping(
                    vector_id=len(texts_to_embed),
                    record_id=record.id,
                    dataset_id=dataset_id,
                    user_id=current_user.id,
                    source_row_number=record.source_row_number,
                    content_hash=record.content_hash,
                )
            )
            texts_to_embed.append(text_repr)

        if not texts_to_embed:
            raise BadRequestError(
                "Dataset contains no valid text records to index for RAG retrieval.",
                error_code="DATASET_HAS_NO_INDEXABLE_RECORDS",
            )

        await self.index_repo.upsert_index_state(
            dataset_id=dataset_id,
            user_id=current_user.id,
            status="indexing",
            embedding_model=self.embedding_service.model_name,
            embedding_dimension=self.embedding_service.dimension,
            vector_count=0,
            indexed_records=0,
            skipped_records=skipped_records,
            storage_key=None,
            index_metadata={"similarity_metric": "cosine", "index_type": "IndexFlatIP"},
            last_indexed_at=None,
            last_error=None,
        )
        await self.session.commit()

        try:
            vectors = await anyio.to_thread.run_sync(
                self.embedding_service.embed_texts, texts_to_embed
            )
            bundle = await anyio.to_thread.run_sync(
                lambda: FaissVectorStore.build_and_save(
                    settings=self.settings,
                    vectors=vectors,
                    mappings=mappings,
                    user_id=current_user.id,
                    dataset_id=dataset_id,
                    embedding_model=self.embedding_service.model_name,
                )
            )
        except Exception as exc:
            safe_error = (
                exc.detail
                if isinstance(exc, AppException)
                else "Embedding or FAISS indexing failed unexpectedly."
            )
            try:
                await anyio.to_thread.run_sync(
                    lambda: delete_dataset_index_artifacts(
                        self.settings, user_id=current_user.id, dataset_id=dataset_id
                    )
                )
                await self.index_repo.upsert_index_state(
                    dataset_id=dataset_id,
                    user_id=current_user.id,
                    status="failed",
                    embedding_model=self.embedding_service.model_name,
                    embedding_dimension=self.embedding_service.dimension,
                    vector_count=0,
                    indexed_records=0,
                    skipped_records=skipped_records,
                    storage_key=None,
                    index_metadata={
                        "similarity_metric": "cosine",
                        "index_type": "IndexFlatIP",
                    },
                    last_indexed_at=None,
                    last_error=safe_error[:400],
                )
                await self.session.commit()
            except Exception:
                await self.session.rollback()

            if isinstance(exc, AppException):
                raise
            logger.exception("Dataset indexing failed for %s: %s", dataset_id, exc)
            raise ServiceUnavailableError(
                "Dataset semantic index build failed.",
                error_code="RAG_INDEX_BUILD_FAILED",
            ) from exc

        now = datetime.now(timezone.utc)
        storage_key = build_storage_key(current_user.id, dataset_id)
        try:
            row = await self.index_repo.upsert_index_state(
                dataset_id=dataset_id,
                user_id=current_user.id,
                status="indexed",
                embedding_model=bundle.embedding_model,
                embedding_dimension=bundle.embedding_dimension,
                vector_count=len(bundle.mappings),
                indexed_records=len(bundle.mappings),
                skipped_records=skipped_records,
                storage_key=storage_key,
                index_metadata={
                    "similarity_metric": bundle.similarity_metric,
                    "index_type": bundle.index_type,
                    "created_at": bundle.created_at,
                },
                last_indexed_at=now,
                last_error=None,
            )
            await self.session.commit()
            await self.session.refresh(row)
        except Exception as exc:
            await self.session.rollback()
            logger.exception("Failed persisting DatasetIndex metadata for %s: %s", dataset_id, exc)
            raise ServiceUnavailableError(
                "Semantic index built, but database state could not be saved.",
                error_code="RAG_INDEX_METADATA_SAVE_ERROR",
            ) from exc

        logger.info(
            "Dataset FAISS index built (dataset_id=%s, user_id=%s, vectors=%d, skipped=%d)",
            dataset_id,
            current_user.id,
            len(bundle.mappings),
            skipped_records,
        )
        return _to_index_response(dataset_id=dataset_id, row=row, settings=self.settings)

    async def delete_index(
        self, dataset_id: uuid.UUID, current_user: User
    ) -> DatasetIndexDeleteResponse:
        """Delete FAISS index files and DB record for an owned dataset cleanly."""
        await self.require_owned_dataset(dataset_id, current_user)
        existing = await self.index_repo.get_by_dataset_id(dataset_id)
        files_deleted = await anyio.to_thread.run_sync(
            lambda: delete_dataset_index_artifacts(
                self.settings, user_id=current_user.id, dataset_id=dataset_id
            )
        )
        db_deleted = False
        if existing is not None:
            await self.session.delete(existing)
            await self.session.commit()
            db_deleted = True

        removed = bool(files_deleted or db_deleted)
        return DatasetIndexDeleteResponse(
            dataset_id=dataset_id,
            deleted=removed,
            detail="Semantic index removed." if removed else "Dataset was not indexed.",
        )

    async def load_bundle_for_search(
        self,
        dataset_id: uuid.UUID,
        current_user: User,
    ) -> FaissIndexBundle:
        """Load persisted FAISS bundle after enforcing strict ownership & compatibility."""
        bundle = await anyio.to_thread.run_sync(
            lambda: FaissVectorStore.load(
                settings=self.settings,
                user_id=current_user.id,
                dataset_id=dataset_id,
            )
        )
        if bundle.embedding_model != self.embedding_service.model_name:
            raise BadRequestError(
                "Dataset index was built with a different embedding model; rebuild the index.",
                error_code="RAG_INDEX_MODEL_MISMATCH",
            )
        return bundle
