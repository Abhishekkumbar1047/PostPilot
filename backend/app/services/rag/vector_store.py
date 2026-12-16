"""CPU FAISS vector store with atomic persistence and strict user/dataset isolation."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import faiss
import numpy as np

from app.core.config import Settings
from app.core.exceptions import ForbiddenError, ServiceUnavailableError
from app.core.logging import get_logger
from app.services.rag.embedding_service import l2_normalize_matrix

logger = get_logger(__name__)

_INDEX_FILENAME = "index.faiss"
_META_FILENAME = "metadata.json"


@dataclass(slots=True, frozen=True)
class VectorRecordMapping:
    """Deterministic correspondence between FAISS row offset and PostgreSQL DatasetRecord."""

    vector_id: int
    record_id: uuid.UUID
    dataset_id: uuid.UUID
    user_id: uuid.UUID
    source_row_number: int
    content_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "vector_id": self.vector_id,
            "record_id": str(self.record_id),
            "dataset_id": str(self.dataset_id),
            "user_id": str(self.user_id),
            "source_row_number": self.source_row_number,
            "content_hash": self.content_hash,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "VectorRecordMapping":
        return cls(
            vector_id=int(raw["vector_id"]),
            record_id=uuid.UUID(str(raw["record_id"])),
            dataset_id=uuid.UUID(str(raw["dataset_id"])),
            user_id=uuid.UUID(str(raw["user_id"])),
            source_row_number=int(raw["source_row_number"]),
            content_hash=str(raw["content_hash"]),
        )


@dataclass(slots=True)
class VectorSearchHit:
    """Raw similarity hit produced by FAISS cosine inner-product search."""

    mapping: VectorRecordMapping
    similarity_score: float


@dataclass(slots=True)
class FaissIndexBundle:
    """In-memory handle pairing a FAISS `IndexFlatIP` with its record mappings."""

    index: faiss.Index
    mappings: list[VectorRecordMapping]
    embedding_model: str
    embedding_dimension: int
    created_at: str
    user_id: uuid.UUID
    dataset_id: uuid.UUID
    index_type: str = "IndexFlatIP"
    similarity_metric: str = "cosine"


def resolve_dataset_index_dir(
    settings: Settings, *, user_id: uuid.UUID, dataset_id: uuid.UUID
) -> Path:
    """Return a containment-verified directory path for one user's dataset FAISS artifacts."""
    root = settings.resolve_project_path(settings.RAG_INDEX_STORAGE_DIR).resolve()
    target = (root / str(user_id) / str(dataset_id)).resolve()
    if not target.is_relative_to(root):
        raise ForbiddenError("Invalid index storage path.", error_code="INVALID_INDEX_PATH")
    return target


def build_storage_key(user_id: uuid.UUID, dataset_id: uuid.UUID) -> str:
    """Return relative server-managed storage key without exposing filesystem root paths."""
    return f"{user_id}/{dataset_id}"


def delete_dataset_index_artifacts(
    settings: Settings, *, user_id: uuid.UUID, dataset_id: uuid.UUID
) -> bool:
    """Delete persisted FAISS index and metadata files for a dataset cleanly."""
    target_dir = resolve_dataset_index_dir(settings, user_id=user_id, dataset_id=dataset_id)
    if not target_dir.exists():
        return False
    try:
        shutil.rmtree(target_dir, ignore_errors=False)
        parent = target_dir.parent
        if parent.exists() and not any(parent.iterdir()):
            parent.rmdir()
        return True
    except OSError as exc:
        logger.warning("Failed cleaning index directory for dataset %s: %s", dataset_id, exc)
        return False


class FaissVectorStore:
    """Handles CPU FAISS index creation, atomic save/load, and cosine similarity search."""

    @staticmethod
    def build_and_save(
        *,
        settings: Settings,
        vectors: np.ndarray,
        mappings: list[VectorRecordMapping],
        user_id: uuid.UUID,
        dataset_id: uuid.UUID,
        embedding_model: str,
    ) -> FaissIndexBundle:
        """Build an `IndexFlatIP` index over normalized float32 vectors and save atomically."""
        normalized = l2_normalize_matrix(vectors)
        if normalized.shape[0] != len(mappings):
            raise ValueError("Vector count does not match mapping metadata count.")

        dimension = int(normalized.shape[1])
        index = faiss.IndexFlatIP(dimension)
        index.add(normalized)

        created_at = datetime.now(timezone.utc).isoformat()
        target_dir = resolve_dataset_index_dir(settings, user_id=user_id, dataset_id=dataset_id)
        target_dir.mkdir(parents=True, exist_ok=True)

        metadata_payload = {
            "user_id": str(user_id),
            "dataset_id": str(dataset_id),
            "embedding_model": embedding_model,
            "embedding_dimension": dimension,
            "vector_count": len(mappings),
            "index_type": "IndexFlatIP",
            "similarity_metric": "cosine",
            "created_at": created_at,
            "mappings": [m.to_dict() for m in mappings],
        }

        index_path = target_dir / _INDEX_FILENAME
        meta_path = target_dir / _META_FILENAME

        fd_idx, tmp_idx_name = tempfile.mkstemp(dir=target_dir, prefix=".tmp_idx_", suffix=".faiss")
        os.close(fd_idx)
        fd_meta, tmp_meta_name = tempfile.mkstemp(dir=target_dir, prefix=".tmp_meta_", suffix=".json")
        try:
            faiss.write_index(index, tmp_idx_name)
            with os.fdopen(fd_meta, "w", encoding="utf-8") as handle:
                json.dump(metadata_payload, handle, ensure_ascii=True)
            os.replace(tmp_idx_name, index_path)
            os.replace(tmp_meta_name, meta_path)
        except Exception as exc:
            for cleanup in (tmp_idx_name, tmp_meta_name):
                try:
                    os.unlink(cleanup)
                except OSError:
                    pass
            logger.error("Failed writing FAISS index for dataset %s: %s", dataset_id, exc)
            raise ServiceUnavailableError(
                "FAISS index artifacts could not be saved.",
                error_code="FAISS_PERSISTENCE_ERROR",
            ) from exc

        return FaissIndexBundle(
            index=index,
            mappings=mappings,
            embedding_model=embedding_model,
            embedding_dimension=dimension,
            created_at=created_at,
            user_id=user_id,
            dataset_id=dataset_id,
        )

    @staticmethod
    def load(
        *,
        settings: Settings,
        user_id: uuid.UUID,
        dataset_id: uuid.UUID,
    ) -> FaissIndexBundle:
        """Load persisted FAISS index + metadata strictly verifying owner/dataset integrity."""
        target_dir = resolve_dataset_index_dir(settings, user_id=user_id, dataset_id=dataset_id)
        index_path = target_dir / _INDEX_FILENAME
        meta_path = target_dir / _META_FILENAME
        if not index_path.is_file() or not meta_path.is_file():
            raise ServiceUnavailableError(
                "Semantic index artifacts for the dataset are missing; please rebuild the index.",
                error_code="RAG_INDEX_ARTIFACTS_MISSING",
            )

        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            loaded_user_id = uuid.UUID(str(meta["user_id"]))
            loaded_dataset_id = uuid.UUID(str(meta["dataset_id"]))
            if loaded_user_id != user_id or loaded_dataset_id != dataset_id:
                raise ForbiddenError(
                    "Index artifact ownership verification failed.",
                    error_code="RAG_INDEX_OWNERSHIP_MISMATCH",
                )
            mappings = [VectorRecordMapping.from_dict(item) for item in meta.get("mappings", [])]
            index = faiss.read_index(str(index_path))
        except ForbiddenError:
            raise
        except Exception as exc:
            logger.error("Corrupt FAISS index artifacts for dataset %s: %s", dataset_id, exc)
            raise ServiceUnavailableError(
                "Stored semantic index appears corrupt; please rebuild the dataset index.",
                error_code="RAG_INDEX_CORRUPT",
            ) from exc

        expected_dim = int(meta["embedding_dimension"])
        if index.d != expected_dim or index.ntotal != len(mappings):
            raise ServiceUnavailableError(
                "Stored semantic index metadata does not match vector count or dimension.",
                error_code="RAG_INDEX_INCONSISTENT",
            )

        return FaissIndexBundle(
            index=index,
            mappings=mappings,
            embedding_model=str(meta["embedding_model"]),
            embedding_dimension=expected_dim,
            created_at=str(meta.get("created_at", "")),
            user_id=loaded_user_id,
            dataset_id=loaded_dataset_id,
            index_type=str(meta.get("index_type", "IndexFlatIP")),
            similarity_metric=str(meta.get("similarity_metric", "cosine")),
        )

    @staticmethod
    def search(
        bundle: FaissIndexBundle,
        *,
        query_vector: np.ndarray,
        top_k: int,
    ) -> list[VectorSearchHit]:
        """Run exact cosine similarity search against a loaded `IndexFlatIP` bundle."""
        if bundle.index.ntotal == 0 or not bundle.mappings:
            return []

        normalized_q = l2_normalize_matrix(query_vector)
        if int(normalized_q.shape[1]) != bundle.embedding_dimension:
            raise ServiceUnavailableError(
                "Query vector dimension does not match the indexed dataset dimension.",
                error_code="RAG_INDEX_DIMENSION_MISMATCH",
            )

        k = max(1, min(int(top_k), int(bundle.index.ntotal)))
        scores, indices = bundle.index.search(normalized_q, k)

        hits: list[VectorSearchHit] = []
        for idx, raw_score in zip(indices[0].tolist(), scores[0].tolist()):
            if idx < 0 or idx >= len(bundle.mappings):
                continue
            clamped_score = float(max(-1.0, min(1.0, raw_score)))
            hits.append(
                VectorSearchHit(
                    mapping=bundle.mappings[idx],
                    similarity_score=clamped_score,
                )
            )
        return hits
