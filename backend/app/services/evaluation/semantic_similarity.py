"""Capability-gated Sentence Transformer semantic cosine similarity evaluator."""

from __future__ import annotations

import importlib.util

import numpy as np

from app.core.config import Settings
from app.services.evaluation.base import MetricResult
from app.services.rag.embedding_service import (
    BaseEmbeddingService,
    SentenceTransformerEmbeddingService,
)


def is_semantic_similarity_available(
    settings: Settings,
    *,
    embedding_service: BaseEmbeddingService | None = None,
) -> tuple[bool, str | None]:
    """Return True if an injected embedder or locally cached SentenceTransformer is usable."""
    if embedding_service is not None and not isinstance(
        embedding_service, SentenceTransformerEmbeddingService
    ):
        # Explicit non-HF test/mock embedder injected cleanly
        return True, None

    if importlib.util.find_spec("sentence_transformers") is None:
        return (
            False,
            "Package 'sentence-transformers' is not installed.",
        )

    if not settings.EVAL_ALLOW_AUTO_MODEL_DOWNLOAD:
        try:
            from huggingface_hub import try_to_load_from_cache

            cached = try_to_load_from_cache(
                repo_id=settings.EMBEDDING_MODEL_NAME, filename="config.json"
            )
            if cached is None:
                return (
                    False,
                    f"Embedding model '{settings.EMBEDDING_MODEL_NAME}' is not cached locally and automatic downloads are disabled.",
                )
        except Exception:
            return (
                False,
                f"Unable to confirm local cache for embedding model '{settings.EMBEDDING_MODEL_NAME}'.",
            )
    return True, None


def compute_semantic_similarity(
    generated_text: str,
    reference_text: str | None,
    *,
    settings: Settings,
    embedding_service: BaseEmbeddingService | None = None,
) -> MetricResult:
    """Compute normalized embedding cosine similarity strictly when reference & embedder exist."""
    model_id = (
        embedding_service.model_name
        if embedding_service is not None
        else settings.EMBEDDING_MODEL_NAME
    )

    if not reference_text or not reference_text.strip():
        return MetricResult(
            name="semantic_similarity",
            status="unavailable",
            score=None,
            reason="Reference post text is required to compute reference semantic similarity.",
            method_label=f"cosine:{model_id}",
            limitation="Requires explicit reference post text.",
        )

    available, block_reason = is_semantic_similarity_available(
        settings, embedding_service=embedding_service
    )
    if not available:
        return MetricResult(
            name="semantic_similarity",
            status="unavailable",
            score=None,
            reason=block_reason,
            method_label=f"cosine:{model_id}",
            limitation="Requires locally cached embedding model or explicit embedder service.",
        )

    if not generated_text.strip():
        return MetricResult(
            name="semantic_similarity",
            status="unavailable",
            score=None,
            reason="Generated content is empty.",
            method_label=f"cosine:{model_id}",
        )

    service = embedding_service or SentenceTransformerEmbeddingService(settings)
    try:
        vectors = service.embed_texts([generated_text.strip(), reference_text.strip()])
        cosine = float(np.dot(vectors[0], vectors[1]))
        cosine = round(max(-1.0, min(1.0, cosine)), 4)
        return MetricResult(
            name="semantic_similarity",
            status="computed",
            score=cosine,
            subscores={"cosine_similarity": cosine},
            details={"embedding_model": service.model_name, "dimension": int(vectors.shape[1])},
            method_label=f"cosine:{service.model_name}",
            limitation="Measures dense vector proximity (cosine) rather than factual correctness.",
        )
    except Exception:
        return MetricResult(
            name="semantic_similarity",
            status="unavailable",
            score=None,
            reason="Embedding encoding failed while computing semantic similarity.",
            method_label=f"cosine:{model_id}",
        )
