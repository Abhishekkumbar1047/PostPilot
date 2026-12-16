"""API v1 router aggregating all versioned endpoint groups."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    datasets,
    evaluation,
    finetuning,
    generation,
    health,
    rag,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["Health & Status"])
api_router.include_router(auth.router, tags=["Authentication"])
api_router.include_router(generation.router, tags=["AI Content Generation"])
api_router.include_router(datasets.router, tags=["Dataset Processing"])
api_router.include_router(rag.router, tags=["RAG & Semantic Retrieval"])
api_router.include_router(finetuning.router, tags=["LoRA / QLoRA Fine-Tuning"])
api_router.include_router(evaluation.router, tags=["Model Evaluation & Comparison"])
