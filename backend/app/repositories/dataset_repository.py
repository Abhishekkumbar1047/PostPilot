"""Repository operations for Stage 7 Dataset and DatasetRecord persistence."""

from __future__ import annotations

import uuid
from typing import Literal

from sqlalchemy import asc, delete, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.dataset import Dataset, DatasetRecord
from app.repositories.base import BaseRepository


class DatasetRepository(BaseRepository[Dataset]):
    """Data-access layer for user-owned Dataset metadata and normalized DatasetRecords."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Dataset)

    async def get_owned_dataset(
        self, dataset_id: uuid.UUID, user_id: uuid.UUID
    ) -> Dataset | None:
        """Fetch dataset only when present; callers enforce ownership."""
        stmt = select(Dataset).where(Dataset.id == dataset_id, Dataset.user_id == user_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id_raw(self, dataset_id: uuid.UUID) -> Dataset | None:
        """Fetch dataset by ID regardless of owner so services can emit 403 vs 404."""
        stmt = select(Dataset).where(Dataset.id == dataset_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_for_user(
        self,
        user_id: uuid.UUID,
        *,
        page: int = 1,
        page_size: int = 20,
        sort_by: Literal["created_at", "name", "total_records"] = "created_at",
        sort_order: Literal["asc", "desc"] = "desc",
        status_filter: str | None = None,
        search: str | None = None,
    ) -> tuple[list[Dataset], int]:
        """List paginated datasets belonging strictly to `user_id`."""
        filters = [Dataset.user_id == user_id]
        if status_filter and status_filter != "all":
            filters.append(Dataset.status == status_filter)
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            filters.append(
                Dataset.name.ilike(pattern) | Dataset.original_filename.ilike(pattern)
            )

        count_stmt = select(func.count(Dataset.id)).where(*filters)
        total = int((await self.session.execute(count_stmt)).scalar_one())

        sort_col = {
            "name": Dataset.name,
            "total_records": Dataset.total_records,
            "created_at": Dataset.created_at,
        }.get(sort_by, Dataset.created_at)
        order_expr = asc(sort_col) if sort_order == "asc" else desc(sort_col)

        stmt = (
            select(Dataset)
            .where(*filters)
            .order_by(order_expr)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = list((await self.session.execute(stmt)).scalars().all())
        return rows, total

    async def replace_records_in_batches(
        self,
        dataset_id: uuid.UUID,
        records: list[DatasetRecord],
        *,
        batch_size: int,
    ) -> None:
        """Delete previous records (if reprocessing) and insert fresh records in bounded batches."""
        await self.session.execute(
            delete(DatasetRecord).where(DatasetRecord.dataset_id == dataset_id)
        )
        await self.session.flush()

        for offset in range(0, len(records), batch_size):
            batch = records[offset : offset + batch_size]
            self.session.add_all(batch)
            await self.session.flush()

    async def list_records_for_dataset(
        self,
        dataset_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[DatasetRecord], int]:
        """Return paginated DatasetRecords ordered deterministically by source_row_number."""
        filters = [
            DatasetRecord.dataset_id == dataset_id,
            DatasetRecord.user_id == user_id,
        ]
        total = int(
            (
                await self.session.execute(select(func.count(DatasetRecord.id)).where(*filters))
            ).scalar_one()
        )
        stmt = (
            select(DatasetRecord)
            .where(*filters)
            .order_by(asc(DatasetRecord.source_row_number))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total
