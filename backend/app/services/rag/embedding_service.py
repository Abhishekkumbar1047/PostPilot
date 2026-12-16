"""CPU-safe Sentence Transformers embedding service and canonical text builders."""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from typing import Any

import numpy as np

from app.core.config import Settings
from app.core.exceptions import BadRequestError, ServiceUnavailableError
from app.core.logging import get_logger
from app.models.dataset import DatasetRecord

logger = get_logger(__name__)

_ST_MODEL_CACHE: dict[str, Any] = {}
_ST_MODEL_LOCK = threading.Lock()


def l2_normalize_matrix(vectors: np.ndarray) -> np.ndarray:
    """Validate finite 2D float32 vectors and L2-normalize each row for cosine inner product."""
    arr = np.asarray(vectors, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.ndim != 2 or arr.shape[0] == 0 or arr.shape[1] == 0:
        raise BadRequestError(
            "Embedding matrix must be a non-empty 2D array.",
            error_code="INVALID_EMBEDDING_SHAPE",
        )
    if not np.all(np.isfinite(arr)):
        raise ServiceUnavailableError(
            "Embedding model produced non-finite vector values.",
            error_code="INVALID_EMBEDDING_VALUES",
        )
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    if np.any(norms <= 1e-12):
        raise ServiceUnavailableError(
            "Embedding model produced a zero-norm vector that cannot be normalized.",
            error_code="ZERO_NORM_EMBEDDING",
        )
    normalized = (arr / norms).astype(np.float32, copy=False)
    return np.ascontiguousarray(normalized, dtype=np.float32)


def build_record_embedding_text(record: DatasetRecord) -> str:
    """Build deterministic semantic text representation from a cleaned DatasetRecord.

    Uses post content as the primary signal alongside optional normalized metadata
    (`topic`, `tone`, `audience`, `title`, and `hashtags`) without fabricating fields.
    """
    content = (record.content or "").strip()
    if not content:
        return ""

    parts: list[str] = []
    meta_tokens: list[str] = []
    if record.topic and record.topic.strip():
        meta_tokens.append(f"Topic: {record.topic.strip()}")
    if record.tone and record.tone.strip():
        meta_tokens.append(f"Tone: {record.tone.strip()}")
    if record.audience and record.audience.strip():
        meta_tokens.append(f"Audience: {record.audience.strip()}")
    if meta_tokens:
        parts.append(" | ".join(meta_tokens))

    if record.title and record.title.strip():
        parts.append(f"Title: {record.title.strip()}")

    parts.append(content)

    hashtags = [str(tag).strip() for tag in (record.hashtags or []) if str(tag).strip()]
    if hashtags:
        parts.append(f"Hashtags: {' '.join(hashtags[:10])}")

    return "\n".join(parts)


def build_query_text(
    *,
    topic: str,
    target_audience: str | None = None,
    tone: str | None = None,
    post_format: str | None = None,
    description: str | None = None,
    keywords: list[str] | None = None,
) -> str:
    """Construct canonical semantic search query aligned with record embedding text."""
    topic_clean = topic.strip()
    if not topic_clean:
        raise BadRequestError(
            "Query topic cannot be empty for semantic retrieval.",
            error_code="EMPTY_RETRIEVAL_QUERY",
        )

    parts: list[str] = []
    meta_tokens = [f"Topic: {topic_clean}"]
    if tone and tone.strip():
        meta_tokens.append(f"Tone: {tone.strip()}")
    if target_audience and target_audience.strip():
        meta_tokens.append(f"Audience: {target_audience.strip()}")
    if post_format and post_format.strip():
        meta_tokens.append(f"Format: {post_format.strip()}")
    parts.append(" | ".join(meta_tokens))

    if description and description.strip():
        parts.append(description.strip())

    clean_keywords = [kw.strip() for kw in (keywords or []) if kw and kw.strip()]
    if clean_keywords:
        parts.append(f"Keywords: {', '.join(clean_keywords)}")

    return "\n".join(parts)


class BaseEmbeddingService(ABC):
    """Abstract embedding contract enabling SentenceTransformers or deterministic test doubles."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Identifier of the configured embedding model."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Expected embedding vector dimensionality."""

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> np.ndarray:
        """Encode one or more non-empty texts into L2-normalized float32 vectors `(N, D)`."""

    def embed_query(self, text: str) -> np.ndarray:
        """Encode a single non-empty query into a 2D normalized float32 array `(1, D)`."""
        cleaned = text.strip()
        if not cleaned:
            raise BadRequestError(
                "Retrieval query cannot be empty.",
                error_code="EMPTY_RETRIEVAL_QUERY",
            )
        return self.embed_texts([cleaned])


def _load_sentence_transformer(model_name: str) -> Any:
    """Lazily load and cache a SentenceTransformer model configured strictly for CPU inference."""
    with _ST_MODEL_LOCK:
        cached = _ST_MODEL_CACHE.get(model_name)
        if cached is not None:
            return cached
        try:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(model_name, device="cpu")
        except Exception as exc:
            logger.error("Failed loading embedding model '%s': %s", model_name, exc)
            raise ServiceUnavailableError(
                f"Embedding model '{model_name}' could not be loaded on CPU.",
                error_code="EMBEDDING_MODEL_UNAVAILABLE",
            ) from exc
        _ST_MODEL_CACHE[model_name] = model
        return model


class SentenceTransformerEmbeddingService(BaseEmbeddingService):
    """Reusable CPU-only Sentence Transformers encoder with dimension checks and normalization."""

    def __init__(self, settings: Settings) -> None:
        self._model_name = settings.EMBEDDING_MODEL_NAME.strip()
        self._expected_dimension = settings.RAG_EMBEDDING_DIMENSION
        self._batch_size = settings.RAG_INDEX_BATCH_SIZE

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        model = _ST_MODEL_CACHE.get(self._model_name)
        if model is not None:
            dim = model.get_sentence_embedding_dimension()
            if isinstance(dim, int) and dim > 0:
                return dim
        return self._expected_dimension

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        cleaned = [text.strip() for text in texts if text and text.strip()]
        if len(cleaned) != len(texts) or not cleaned:
            raise BadRequestError(
                "All texts supplied for embedding must be non-empty.",
                error_code="EMPTY_EMBEDDING_INPUT",
            )

        model = _load_sentence_transformer(self._model_name)
        try:
            raw_vectors = model.encode(
                cleaned,
                batch_size=self._batch_size,
                show_progress_bar=False,
                convert_to_numpy=True,
                normalize_embeddings=True,
            )
        except Exception as exc:
            logger.error("SentenceTransformer encoding failed: %s", exc)
            raise ServiceUnavailableError(
                "Embedding generation failed while encoding text.",
                error_code="EMBEDDING_ENCODE_FAILED",
            ) from exc

        normalized = l2_normalize_matrix(raw_vectors)
        actual_dim = int(normalized.shape[1])
        model_dim = model.get_sentence_embedding_dimension()
        if isinstance(model_dim, int) and model_dim > 0 and actual_dim != model_dim:
            raise ServiceUnavailableError(
                "Embedding output dimensionality mismatched model configuration.",
                error_code="EMBEDDING_DIMENSION_MISMATCH",
            )
        return normalized
