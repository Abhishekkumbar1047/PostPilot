"""Leakage-free supervised fine-tuning (SFT) dataset preparation from Stage 7 records."""

from __future__ import annotations

import json
import os
import random
import re
import tempfile
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.models.dataset import Dataset, DatasetRecord
from app.models.user import User
from app.repositories.dataset_repository import DatasetRepository
from app.repositories.rag_repository import DatasetIndexRepository
from app.schemas.finetuning import (
    DatasetPreparationResponse,
    PreparedSFTExamplePreview,
    PrepareFineTuningDatasetRequest,
)
from app.services.finetuning.base import resolve_user_scoped_dir

_WHITESPACE_RE = re.compile(r"\s+")
_INSTRUCTION_PROMPT = (
    "Write an original, scannable LinkedIn post matching the requested topic, "
    "target audience, writing tone, and optional hashtags."
)


@dataclass(slots=True, frozen=True)
class PreparedSFTExample:
    """Single SFT training/validation item preserving full Stage 7 provenance."""

    source_record_id: uuid.UUID
    source_dataset_id: uuid.UUID
    source_row_number: int
    content_hash: str
    split: str
    instruction: str
    input: str
    output: str
    original_excerpt: str

    def to_jsonl_dict(self) -> dict[str, Any]:
        return {
            "instruction": self.instruction,
            "input": self.input,
            "output": self.output,
            "provenance": {
                "source_record_id": str(self.source_record_id),
                "source_dataset_id": str(self.source_dataset_id),
                "source_row_number": self.source_row_number,
                "split": self.split,
            },
        }


@dataclass(slots=True)
class DatasetPreparationBundle:
    """Complete preparation result separating train/val lists from API summary DTO."""

    response: DatasetPreparationResponse
    train_examples: list[PreparedSFTExample]
    val_examples: list[PreparedSFTExample]


def _format_sft_input(record: DatasetRecord) -> str:
    """Build deterministic SFT `input` string from genuine non-fabricated metadata."""
    lines: list[str] = []
    if record.topic and record.topic.strip():
        lines.append(f"Topic: {record.topic.strip()}")
    if record.title and record.title.strip():
        lines.append(f"Title: {record.title.strip()}")
    if record.tone and record.tone.strip():
        lines.append(f"Writing Tone: {record.tone.strip()}")
    if record.audience and record.audience.strip():
        lines.append(f"Target Audience: {record.audience.strip()}")
    if record.hashtags:
        clean_tags = [str(t).strip() for t in record.hashtags[:8] if str(t).strip()]
        if clean_tags:
            lines.append(f"Suggested Hashtags: {' '.join(clean_tags)}")
    if not lines:
        lines.append("Topic: General LinkedIn professional insight")
    return "\n".join(lines)


class FineTuningDatasetPreparer:
    """Transforms strictly user-owned Stage 7 DatasetRecords into clean SFT splits."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.dataset_repo = DatasetRepository(session)
        self.record_repo = DatasetIndexRepository(session)

    async def require_owned_dataset(
        self, dataset_id: uuid.UUID, current_user: User
    ) -> Dataset:
        dataset = await self.dataset_repo.get_by_id_raw(dataset_id)
        if dataset is None:
            raise NotFoundError("Dataset not found.", error_code="DATASET_NOT_FOUND")
        if dataset.user_id != current_user.id:
            raise ForbiddenError(
                "You do not have permission to access this dataset.",
                error_code="DATASET_ACCESS_DENIED",
            )
        return dataset

    async def prepare(
        self,
        request: PrepareFineTuningDatasetRequest,
        current_user: User,
    ) -> DatasetPreparationBundle:
        """Clean, deduplicate, split deterministically, and optionally persist SFT JSONL."""
        dataset = await self.require_owned_dataset(request.dataset_id, current_user)
        records = await self.record_repo.list_records_for_dataset(dataset.id, current_user.id)

        total_source = len(records)
        excluded_records = 0
        duplicates_removed = 0
        seen_keys: set[str] = set()
        unique_valid: list[DatasetRecord] = []

        for rec in records:
            cleaned = _WHITESPACE_RE.sub(" ", (rec.content or "").strip())
            if len(cleaned) < request.min_content_chars:
                excluded_records += 1
                continue
            dedup_key = rec.content_hash or cleaned.lower()
            if dedup_key in seen_keys or cleaned.lower() in seen_keys:
                duplicates_removed += 1
                continue
            seen_keys.add(dedup_key)
            seen_keys.add(cleaned.lower())
            unique_valid.append(rec)
            if len(unique_valid) >= self.settings.FINETUNING_MAX_TRAINING_EXAMPLES:
                break

        eligible = len(unique_valid)
        if eligible < 2:
            empty_resp = DatasetPreparationResponse(
                dataset_id=dataset.id,
                dataset_name=dataset.name,
                total_source_records=total_source,
                eligible_records=eligible,
                excluded_records=excluded_records,
                duplicates_removed=duplicates_removed,
                train_count=eligible,
                val_count=0,
                val_ratio=request.val_ratio,
                seed=request.seed,
                splits_persisted=False,
                preparation_status="insufficient_examples",
                detail=(
                    "At least 2 unique valid records are required to form deterministic train and validation SFT splits."
                ),
                sample_examples=[],
            )
            return DatasetPreparationBundle(
                response=empty_resp,
                train_examples=[],
                val_examples=[],
            )

        # Deterministic seeded shuffle over deduplicated records prevents train/val leakage
        shuffled = list(unique_valid)
        rng = random.Random(request.seed)
        rng.shuffle(shuffled)

        val_count = max(1, min(eligible - 1, round(eligible * request.val_ratio)))
        train_count = eligible - val_count
        train_recs = shuffled[:train_count]
        val_recs = shuffled[train_count:]

        def _convert(rec: DatasetRecord, split_name: str) -> PreparedSFTExample:
            raw_content = (rec.content or "").strip()
            excerpt = raw_content[:200] + ("..." if len(raw_content) > 200 else "")
            return PreparedSFTExample(
                source_record_id=rec.id,
                source_dataset_id=rec.dataset_id,
                source_row_number=rec.source_row_number,
                content_hash=rec.content_hash,
                split=split_name,
                instruction=_INSTRUCTION_PROMPT,
                input=_format_sft_input(rec),
                output=raw_content,
                original_excerpt=excerpt,
            )

        train_examples = [_convert(r, "train") for r in train_recs]
        val_examples = [_convert(r, "val") for r in val_recs]

        persisted = False
        if request.save_splits:
            self._save_jsonl_splits(
                user_id=current_user.id,
                dataset_id=dataset.id,
                train_examples=train_examples,
                val_examples=val_examples,
            )
            persisted = True

        samples = [
            PreparedSFTExamplePreview(
                source_record_id=ex.source_record_id,
                source_dataset_id=ex.source_dataset_id,
                source_row_number=ex.source_row_number,
                split="train" if ex.split == "train" else "val",
                instruction=ex.instruction,
                input=ex.input,
                output=ex.output,
                original_excerpt=ex.original_excerpt,
            )
            for ex in (train_examples[:3] + val_examples[:2])
        ]

        resp = DatasetPreparationResponse(
            dataset_id=dataset.id,
            dataset_name=dataset.name,
            total_source_records=total_source,
            eligible_records=eligible,
            excluded_records=excluded_records,
            duplicates_removed=duplicates_removed,
            train_count=len(train_examples),
            val_count=len(val_examples),
            val_ratio=request.val_ratio,
            seed=request.seed,
            splits_persisted=persisted,
            preparation_status="ready",
            detail=f"Prepared {len(train_examples)} train and {len(val_examples)} validation SFT examples cleanly.",
            sample_examples=samples,
        )
        return DatasetPreparationBundle(
            response=resp,
            train_examples=train_examples,
            val_examples=val_examples,
        )

    def _save_jsonl_splits(
        self,
        *,
        user_id: uuid.UUID,
        dataset_id: uuid.UUID,
        train_examples: list[PreparedSFTExample],
        val_examples: list[PreparedSFTExample],
    ) -> None:
        storage_root = self.settings.resolve_project_path(self.settings.FINETUNING_STORAGE_DIR)
        target_dir = resolve_user_scoped_dir(storage_root, user_id=user_id, entity_id=dataset_id)
        target_dir.mkdir(parents=True, exist_ok=True)

        for filename, items in (("train.jsonl", train_examples), ("val.jsonl", val_examples)):
            target_file = target_dir / filename
            fd, tmp_name = tempfile.mkstemp(dir=target_dir, prefix=f".tmp_{filename}_")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    for item in items:
                        handle.write(json.dumps(item.to_jsonl_dict(), ensure_ascii=True) + "\n")
                os.replace(tmp_name, target_file)
            except OSError as exc:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise ServiceUnavailableError(
                    "Prepared fine-tuning JSONL split could not be written.",
                    error_code="FINETUNING_STORAGE_ERROR",
                ) from exc

    async def prepare_or_raise_for_training(
        self,
        *,
        dataset_id: uuid.UUID,
        val_ratio: float,
        seed: int,
        current_user: User,
    ) -> DatasetPreparationBundle:
        bundle = await self.prepare(
            PrepareFineTuningDatasetRequest(
                dataset_id=dataset_id,
                val_ratio=val_ratio,
                seed=seed,
                save_splits=False,
            ),
            current_user,
        )
        if bundle.response.preparation_status != "ready":
            raise BadRequestError(
                bundle.response.detail,
                error_code="FINETUNING_DATASET_INSUFFICIENT",
            )
        return bundle
