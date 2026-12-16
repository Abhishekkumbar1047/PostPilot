"""Stage 8 RAG & Few-Shot Learning service package."""

from app.services.rag.embedding_service import (
    BaseEmbeddingService,
    SentenceTransformerEmbeddingService,
    build_query_text,
    build_record_embedding_text,
    l2_normalize_matrix,
)
from app.services.rag.index_manager import DatasetIndexManager
from app.services.rag.rag_service import RAGService
from app.services.rag.retrieval_service import RetrievalPipelineResult, RetrievalService
from app.services.rag.vector_store import FaissVectorStore, delete_dataset_index_artifacts

__all__ = [
    "BaseEmbeddingService",
    "DatasetIndexManager",
    "FaissVectorStore",
    "RAGService",
    "RetrievalPipelineResult",
    "RetrievalService",
    "SentenceTransformerEmbeddingService",
    "build_query_text",
    "build_record_embedding_text",
    "delete_dataset_index_artifacts",
    "l2_normalize_matrix",
]
