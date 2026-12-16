"""Capability checks and unified per-example/corpus evaluation metric registry."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.user import User
from app.repositories.finetuning_repository import FineTunedAdapterRepository
from app.repositories.rag_repository import DatasetIndexRepository
from app.schemas.evaluation import (
    EvaluationCapabilitiesResponse,
    EvaluationMetricName,
    MethodCapabilityStatus,
    MetricCapabilityStatus,
)
from app.services.evaluation.base import MetricResult
from app.services.evaluation.bert_score import compute_bert_score, is_bertscore_available
from app.services.evaluation.bleu import compute_bleu
from app.services.evaluation.diversity import compute_corpus_diversity
from app.services.evaluation.readability import compute_readability
from app.services.evaluation.relevance import compute_relevance
from app.services.evaluation.rouge import compute_rouge
from app.services.evaluation.semantic_similarity import (
    compute_semantic_similarity,
    is_semantic_similarity_available,
)
from app.services.finetuning.adapter_manager import verify_adapter_artifacts_on_disk
from app.services.finetuning.local_inference import (
    BaseLocalLoRAGenerator,
    DefaultLocalLoRAGenerator,
)
from app.services.rag.embedding_service import BaseEmbeddingService


async def inspect_evaluation_capabilities(
    session: AsyncSession,
    settings: Settings,
    *,
    current_user: User,
    embedding_service: BaseEmbeddingService | None = None,
    has_provider_override: bool = False,
    local_lora_generator: BaseLocalLoRAGenerator | None = None,
) -> EvaluationCapabilitiesResponse:
    """Detect genuine availability of each generation arm and evaluation metric."""
    # 1. Standard LLM
    provider_configured = bool(
        has_provider_override or settings.is_groq_configured or settings.is_gemini_configured
    )
    std_status = MethodCapabilityStatus(
        method="standard_llm",
        label="Standard LLM",
        available=provider_configured,
        status="available" if provider_configured else "not_configured",
        reason=(
            None
            if provider_configured
            else "No external AI provider key (GROQ_API_KEY or GEMINI_API_KEY) is configured."
        ),
        details={
            "groq_configured": settings.is_groq_configured,
            "gemini_configured": settings.is_gemini_configured,
            "default_provider": settings.AI_DEFAULT_PROVIDER,
        },
    )

    # 2. RAG + Few-Shot
    user_indexes = await DatasetIndexRepository(session).list_for_user(
        current_user.id, status_filter="indexed"
    )
    ready_indexes = [idx for idx in user_indexes if idx.vector_count > 0]
    sem_ok, sem_reason = is_semantic_similarity_available(
        settings, embedding_service=embedding_service
    )
    rag_available = provider_configured and len(ready_indexes) > 0 and sem_ok
    if not provider_configured:
        rag_reason = "No AI provider key configured for RAG generation."
        rag_state = "not_configured"
    elif not ready_indexes:
        rag_reason = "No indexed FAISS datasets found for this user. Build an index in Datasets first."
        rag_state = "unavailable"
    elif not sem_ok:
        rag_reason = sem_reason
        rag_state = "unavailable"
    else:
        rag_reason = None
        rag_state = "available"

    rag_status = MethodCapabilityStatus(
        method="rag_few_shot",
        label="RAG + Few-Shot",
        available=rag_available,
        status=rag_state,  # type: ignore[arg-type]
        reason=rag_reason,
        details={"indexed_dataset_count": len(ready_indexes)},
    )

    # 3. Local LoRA / QLoRA
    adapters = await FineTunedAdapterRepository(session).list_for_user(
        current_user.id, status_filter="ready"
    )
    verified_adapters = [
        adp
        for adp in adapters
        if verify_adapter_artifacts_on_disk(
            settings,
            user_id=current_user.id,
            adapter_id=adp.id,
            storage_key=adp.storage_key,
        )
    ]
    is_default_lora_stub = isinstance(
        local_lora_generator or DefaultLocalLoRAGenerator(), DefaultLocalLoRAGenerator
    )
    lora_available = bool(verified_adapters) and (not is_default_lora_stub)
    if not verified_adapters:
        lora_reason = "No verified fine-tuned LoRA/QLoRA adapter is registered for your account."
    elif is_default_lora_stub:
        lora_reason = "Verified adapter exists, but local PEFT GPU inference runtime is disabled on this CPU host."
    else:
        lora_reason = None

    lora_status = MethodCapabilityStatus(
        method="local_lora",
        label="Local LoRA / QLoRA",
        available=lora_available,
        status="available" if lora_available else "unavailable",
        reason=lora_reason,
        details={"verified_adapter_count": len(verified_adapters)},
    )

    # Metric Capabilities
    bert_ok, bert_reason = is_bertscore_available(settings)

    metrics_caps = [
        MetricCapabilityStatus(
            metric="bleu",
            label="BLEU-4",
            available=True,
            requires_reference=True,
            status="available",
            reason=None,
            method_label="papineni_bleu4_add1_smoothed",
            limitation="Requires reference text; measures lexical n-gram overlap only.",
        ),
        MetricCapabilityStatus(
            metric="rouge",
            label="ROUGE-1/2/L",
            available=True,
            requires_reference=True,
            status="available",
            reason=None,
            method_label="rouge_f1_overlap",
            limitation="Requires reference text; exact word/sequence recall metric.",
        ),
        MetricCapabilityStatus(
            metric="bert_score",
            label="BERTScore",
            available=bert_ok,
            requires_reference=True,
            status="available" if bert_ok else "unavailable",
            reason=bert_reason,
            method_label=f"bert_score:{settings.EVAL_BERTSCORE_MODEL}",
            limitation="Optional contextual metric; unavailable unless bert-score & local weights exist.",
        ),
        MetricCapabilityStatus(
            metric="semantic_similarity",
            label="Semantic Similarity",
            available=sem_ok,
            requires_reference=True,
            status="available" if sem_ok else "unavailable",
            reason=sem_reason,
            method_label=(
                f"cosine:{embedding_service.model_name}"
                if embedding_service
                else f"cosine:{settings.EMBEDDING_MODEL_NAME}"
            ),
            limitation="Requires reference text and locally available embedding model.",
        ),
        MetricCapabilityStatus(
            metric="relevance",
            label="Content Relevance",
            available=True,
            requires_reference=False,
            status="available",
            reason=None,
            method_label="deterministic_lexical_topic_alignment",
            limitation="Deterministic topic/keyword overlap only (no LLM-as-a-judge).",
        ),
        MetricCapabilityStatus(
            metric="readability",
            label="Readability (Flesch EN)",
            available=True,
            requires_reference=False,
            status="available",
            reason=None,
            method_label="flesch_reading_ease_en",
            limitation="English-specific Flesch formula; unavailable for non-English texts.",
        ),
        MetricCapabilityStatus(
            metric="diversity",
            label="Lexical Diversity",
            available=True,
            requires_reference=False,
            status="available",
            reason=None,
            method_label="distinct_n_and_pairwise_jaccard",
            limitation="Requires >= 2 outputs per method; measures variation, not quality.",
        ),
        MetricCapabilityStatus(
            metric="performance",
            label="Generation Performance",
            available=True,
            requires_reference=False,
            status="available",
            reason=None,
            method_label="observed_runtime_telemetry",
            limitation="Reports real latency & tokens; cost omitted without verified pricing.",
        ),
    ]

    return EvaluationCapabilitiesResponse(
        methods=[std_status, rag_status, lora_status],
        metrics=metrics_caps,
        max_examples_per_run=settings.EVAL_MAX_EXAMPLES_PER_RUN,
        auto_model_download_enabled=settings.EVAL_ALLOW_AUTO_MODEL_DOWNLOAD,
        cost_estimation_enabled=settings.EVAL_ENABLE_COST_ESTIMATION,
    )


def evaluate_single_output_metrics(
    *,
    generated_text: str,
    prompt_text: str,
    topic: str,
    keywords: list[str],
    reference_text: str | None,
    language: str,
    selected_metrics: list[EvaluationMetricName | str],
    settings: Settings,
    embedding_service: BaseEmbeddingService | None = None,
) -> dict[str, dict]:
    """Run all selected per-example metrics cleanly without fabricating unavailable scores."""
    metric_results: dict[str, dict] = {}
    selected = set(selected_metrics)

    if "bleu" in selected:
        metric_results["bleu"] = compute_bleu(generated_text, reference_text).to_dict()
    if "rouge" in selected:
        metric_results["rouge"] = compute_rouge(generated_text, reference_text).to_dict()
    if "bert_score" in selected:
        metric_results["bert_score"] = compute_bert_score(
            generated_text, reference_text, settings=settings
        ).to_dict()
    if "semantic_similarity" in selected:
        metric_results["semantic_similarity"] = compute_semantic_similarity(
            generated_text,
            reference_text,
            settings=settings,
            embedding_service=embedding_service,
        ).to_dict()
    if "relevance" in selected:
        metric_results["relevance"] = compute_relevance(
            generated_text,
            topic=topic,
            prompt_text=prompt_text,
            keywords=keywords,
            reference_text=reference_text,
        ).to_dict()
    if "readability" in selected:
        metric_results["readability"] = compute_readability(
            generated_text, language=language
        ).to_dict()

    return metric_results


__all__ = [
    "MetricResult",
    "compute_corpus_diversity",
    "evaluate_single_output_metrics",
    "inspect_evaluation_capabilities",
]
