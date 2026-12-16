"""Repository layer for Stage 8 DatasetIndex and DatasetRecord vector lookup."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.dataset import Dataset, DatasetRecord
from app.models.dataset_index import DatasetIndex
from app.repositories.base import BaseRepository


class DatasetIndexRepository(BaseRepository[DatasetIndex]):
    """Data-access layer for per-dataset FAISS index state and user-owned records."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, DatasetIndex)

    async def get_by_dataset_id(self, dataset_id: uuid.UUID) -> DatasetIndex | None:
        """Fetch index state row for a dataset."""
        stmt = select(DatasetIndex).where(DatasetIndex.dataset_id == dataset_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_for_user(
        self,
        user_id: uuid.UUID,
        *,
        status_filter: str | None = None,
        dataset_ids: list[uuid.UUID] | None = None,
    ) -> list[DatasetIndex]:
        """List index rows strictly belonging to `user_id`."""
        filters: list[Any] = [DatasetIndex.user_id == user_id]
        if status_filter is not None:
            filters.append(DatasetIndex.status == status_filter)
        if dataset_ids is not None:
            filters.append(DatasetIndex.dataset_id.in_(dataset_ids))
        stmt = select(DatasetIndex).where(*filters).order_by(DatasetIndex.updated_at.desc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def upsert_index_state(
        self,
        *,
        dataset_id: uuid.UUID,
        user_id: uuid.UUID,
        status: str,
        embedding_model: str,
        embedding_dimension: int,
        vector_count: int,
        indexed_records: int,
        skipped_records: int,
        storage_key: str | None,
        index_metadata: dict[str, Any],
        last_indexed_at: datetime | None,
        last_error: str | None,
    ) -> DatasetIndex:
        """Create or update the canonical DatasetIndex record for `dataset_id`."""
        existing = await self.get_by_dataset_id(dataset_id)
        if existing is None:
            existing = DatasetIndex(
                dataset_id=dataset_id,
                user_id=user_id,
                status=status,
                embedding_model=embedding_model,
                embedding_dimension=embedding_dimension,
                vector_count=vector_count,
                indexed_records=indexed_records,
                skipped_records=skipped_records,
                storage_key=storage_key,
                index_metadata=index_metadata,
                last_indexed_at=last_indexed_at,
                last_error=last_error,
            )
            self.session.add(existing)
        else:
            existing.status = status
            existing.embedding_model = embedding_model
            existing.embedding_dimension = embedding_dimension
            existing.vector_count = vector_count
            existing.indexed_records = indexed_records
            existing.skipped_records = skipped_records
            existing.storage_key = storage_key
            existing.index_metadata = index_metadata
            existing.last_indexed_at = last_indexed_at
            existing.last_error = last_error
        await self.session.flush()
        return existing

    async def list_records_for_dataset(
        self, dataset_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[DatasetRecord]:
        """Return ordered DatasetRecord rows strictly owned by `user_id`."""
        stmt = (
            select(DatasetRecord)
            .where(DatasetRecord.dataset_id == dataset_id, DatasetRecord.user_id == user_id)
            .order_by(DatasetRecord.source_row_number.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def fetch_records_and_dataset_names(
        self,
        record_ids: list[uuid.UUID],
        *,
        user_id: uuid.UUID,
    ) -> dict[uuid.UUID, tuple[DatasetRecord, str]]:
        """Hydrate DatasetRecord rows and dataset names scoped strictly to `user_id`."""
        if not record_ids:
            return {}
        stmt = (
            select(DatasetRecord, Dataset.name)
            .join(Dataset, Dataset.id == DatasetRecord.dataset_id)
            .where(DatasetRecord.id.in_(record_ids), DatasetRecord.user_id == user_id)
        )
        rows = (await self.session.execute(stmt)).all()
        return {record.id: (record, dataset_name) for record, dataset_name in rows}
