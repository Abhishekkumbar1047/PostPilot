"""Stage 10 tests for evaluation datasets, deterministic metrics, runs, comparisons & human review."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import (
    get_embedding_service,
    get_hardware_probe,
    get_local_lora_generator,
)
from app.api.v1.endpoints.generation import get_ai_provider_factory
from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError
from app.db.base import Base
from app.main import create_application
from app.models.evaluation_benchmark import EvaluationRun
from app.models.finetuning import FineTunedAdapter, FineTuningJob
from app.services.ai.base import (
    AIProvider,
    ProviderGenerationRequest,
    ProviderGenerationResult,
    ProviderName,
)
from app.services.ai.provider_factory import AIProviderFactory
from app.services.evaluation.bert_score import compute_bert_score
from app.services.evaluation.bleu import compute_bleu
from app.services.evaluation.diversity import compute_corpus_diversity
from app.services.evaluation.performance import GenerationTelemetrySample, summarize_performance
from app.services.evaluation.readability import compute_readability
from app.services.evaluation.relevance import compute_relevance
from app.services.evaluation.rouge import compute_rouge
from app.services.evaluation.semantic_similarity import compute_semantic_similarity
from app.services.finetuning.hardware_check import BaseHardwareProbe, RawHardwareSnapshot
from app.services.finetuning.local_inference import BaseLocalLoRAGenerator
from app.services.rag.embedding_service import BaseEmbeddingService, l2_normalize_matrix


class _MockEmbedder(BaseEmbeddingService):
    @property
    def model_name(self) -> str:
        return "test/mock-eval-embedder"

    @property
    def dimension(self) -> int:
        return 8

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        rows: list[np.ndarray] = []
        for text in texts:
            lowered = text.lower()
            vec = np.zeros(8, dtype=np.float32)
            if any(k in lowered for k in ("fastapi", "postgres", "backend", "api", "latency")):
                vec[0] += 1.0
            if any(k in lowered for k in ("team", "culture", "mentoring", "career")):
                vec[1] += 1.0
            if np.linalg.norm(vec) <= 1e-8:
                vec[7] = 1.0
            rows.append(vec)
        return l2_normalize_matrix(np.vstack(rows))


class _TestAIProvider(AIProvider):
    def __init__(self, *, fail_on_substring: str | None = None) -> None:
        self.provider_name: ProviderName = "groq"
        self.fail_on_substring = fail_on_substring
        self.calls: list[ProviderGenerationRequest] = []

    @property
    def model_name(self) -> str:
        return "llama-3.1-8b-instant"

    def is_configured(self) -> bool:
        return True

    async def generate(
        self,
        request: ProviderGenerationRequest,
        *,
        timeout_seconds: float,
    ) -> ProviderGenerationResult:
        self.calls.append(request)
        if self.fail_on_substring and self.fail_on_substring.lower() in request.user_prompt.lower():
            raise ServiceUnavailableError(
                "Simulated upstream provider failure on specific prompt.",
                error_code="MOCK_PROVIDER_FAILURE",
            )
        is_rag = "retrieved" in request.system_instruction.lower() or "exemplar" in request.user_prompt.lower()
        body = (
            "FastAPI async connection pools cut PostgreSQL p95 latency cleanly.\n\n"
            "Keep pool sizes explicit, measure real query plans, and avoid blind retries.\n\n"
            "What query bottleneck surprised you last week?"
            if is_rag
            else "FastAPI and PostgreSQL pair well for reliable backend APIs.\n\n"
            "Measure latency early and ship predictable services."
        )
        return ProviderGenerationResult(
            provider="groq",
            model="llama-3.1-8b-instant",
            raw_text=json.dumps(
                {
                    "hook": body.splitlines()[0],
                    "content": body,
                    "hashtags": ["#FastAPI", "#PostgreSQL"],
                    "call_to_action": "What query bottleneck surprised you last week?",
                }
            ),
            latency_ms=48 if not is_rag else 64,
            prompt_tokens=120 if not is_rag else 210,
            completion_tokens=45 if not is_rag else 55,
        )


class _TestProviderFactory(AIProviderFactory):
    def __init__(self, settings: Settings, provider: AIProvider) -> None:
        super().__init__(settings)
        self._provider = provider

    def get_provider(self, preferred: ProviderName | None = None) -> AIProvider:
        return self._provider


class _MockLoRAGenerator(BaseLocalLoRAGenerator):
    async def generate_with_adapter(
        self,
        *,
        adapter: FineTunedAdapter,
        adapter_dir: Path,
        request: ProviderGenerationRequest,
        settings: Settings,
    ) -> ProviderGenerationResult:
        return ProviderGenerationResult(
            provider="groq",
            model=f"{adapter.base_model}::adapter[{adapter.name}]",
            raw_text=json.dumps(
                {
                    "hook": "Fine-tuned style adapter focuses on practical database discipline.",
                    "content": "Fine-tuned style adapter focuses on practical database discipline.\n\nAlways inspect async SQL execution plans before scaling.",
                    "hashtags": ["#LoRA", "#PostgreSQL"],
                    "call_to_action": "How do you validate query regressions?",
                }
            ),
            latency_ms=35,
            prompt_tokens=95,
            completion_tokens=40,
        )


class _CpuHardwareProbe(BaseHardwareProbe):
    def snapshot(self) -> RawHardwareSnapshot:
        return RawHardwareSnapshot(
            python_version="3.13.15",
            platform_name="Windows 11",
            cpu_count=8,
            system_memory_gb=16.0,
            pytorch_available=True,
            pytorch_version="2.6.0+cpu",
            cuda_available=False,
            gpu_count=0,
            gpu_name=None,
            gpu_memory_gb=None,
            package_versions={"transformers": None, "peft": None, "bitsandbytes": None},
        )


def _make_eval_app(
    tmp_path: Path,
    *,
    provider: AIProvider | None = None,
    embedder: BaseEmbeddingService | None = None,
    lora_generator: BaseLocalLoRAGenerator | None = None,
) -> tuple[TestClient, Settings, Path]:
    db_file = tmp_path / f"stage10_{uuid.uuid4().hex[:8]}.db"
    ds_dir = tmp_path / "dataset_storage"
    rag_dir = tmp_path / "rag_storage"
    adapter_dir = tmp_path / "adapter_storage"
    ft_dir = tmp_path / "ft_storage"
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        SECRET_KEY="stage10-test-jwt-secret-key-at-least-32-chars",
        DATABASE_URL=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        DATASET_STORAGE_DIR=str(ds_dir),
        RAG_INDEX_STORAGE_DIR=str(rag_dir),
        FINETUNING_STORAGE_DIR=str(ft_dir),
        FINETUNING_ADAPTER_STORAGE_DIR=str(adapter_dir),
        EVAL_ALLOW_AUTO_MODEL_DOWNLOAD=False,
        EVAL_ENABLE_COST_ESTIMATION=False,
    )
    app = create_application(settings=settings)
    if provider is not None:
        app.dependency_overrides[get_ai_provider_factory] = lambda: _TestProviderFactory(
            settings, provider
        )
    if embedder is not None:
        app.dependency_overrides[get_embedding_service] = lambda: embedder
    if lora_generator is not None:
        app.dependency_overrides[get_local_lora_generator] = lambda: lora_generator
    app.dependency_overrides[get_hardware_probe] = lambda: _CpuHardwareProbe()

    return TestClient(app), settings, ds_dir


def _ensure_tables(client: TestClient) -> None:
    async def _create() -> None:
        async with client.app.state.db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_create())


def _register_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Stage10 User", "password": "StrongPassword123"},
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['tokens']['access_token']}"}


def _upload_stage7_csv(client: TestClient, headers: dict[str, str]) -> str:
    rows = [
        '"FastAPI async SQLAlchemy connection pooling dramatically lowers p95 query latency.",FastAPI PostgreSQL,educational,Backend Engineers,"#FastAPI #Postgres"',
        '"Explicit PostgreSQL indexes beat blind horizontal scaling when debugging slow endpoints.",PostgreSQL Indexing,educational,Backend Engineers,"#SQL #Perf"',
        '"Clean dependency injection makes FastAPI endpoints deterministic to benchmark.",FastAPI Testing,technical,Python Developers,"#Python #API"',
        '"Avoid shipping unmeasured prompt edits; hold out examples for repeatable comparisons.",LLM Evaluation,analytical,ML Engineers,"#LLM #Eval"',
        '"Short hooks and scannable paragraphs improve LinkedIn technical post readability.",Content Strategy,practical,Tech Leads,"#LinkedIn"',
    ]
    csv_text = "content,topic,tone,audience,hashtags\n" + "\n".join(rows)
    resp = client.post(
        "/api/v1/datasets/upload",
        headers=headers,
        data={"name": "Engineering Benchmark Source"},
        files={"file": ("bench.csv", csv_text.encode("utf-8"), "text/csv")},
    )
    assert resp.status_code == 201
    return str(resp.json()["id"])


# ---------------------------------------------------------------------------
# 1. Deterministic Metric & Capability Unit Tests
# ---------------------------------------------------------------------------


def test_deterministic_metrics_and_optional_metric_gates(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        SECRET_KEY="stage10-test-jwt-secret-key-at-least-32-chars",
        RAG_EMBEDDING_CACHE_DIR=str(tmp_path / "empty_cache"),
        EVAL_ALLOW_AUTO_MODEL_DOWNLOAD=False,
    )
    text = "FastAPI async PostgreSQL pooling improves API latency and reliability.\n\nWhat do you benchmark?"

    bleu = compute_bleu(text, text)
    assert bleu.status == "computed"
    assert bleu.score is not None and bleu.score > 0.99

    rouge = compute_rouge(text, text)
    assert rouge.status == "computed"
    assert rouge.subscores["rouge_1"] == pytest.approx(1.0)
    assert rouge.subscores["rouge_l"] == pytest.approx(1.0)

    # Without reference text, reference-based metrics honestly report unavailable
    assert compute_bleu(text, None).status == "unavailable"
    assert compute_rouge(text, None).status == "unavailable"

    # BERTScore is unavailable when bert-score package is absent
    bert = compute_bert_score(text, text, settings=settings)
    assert bert.status == "unavailable"
    assert bert.reason is not None

    # Semantic similarity reports unavailable when cache directory is empty & auto download disabled
    sem_unavail = compute_semantic_similarity(
        text, text, settings=settings, embedding_service=None
    )
    assert sem_unavail.status == "unavailable"

    # With injected deterministic embedder, semantic similarity computes real cosine similarity
    sem_avail = compute_semantic_similarity(
        text, text, settings=settings, embedding_service=_MockEmbedder()
    )
    assert sem_avail.status == "computed"
    assert sem_avail.score == pytest.approx(1.0)

    rel = compute_relevance(
        text,
        topic="FastAPI PostgreSQL",
        prompt_text="Write about FastAPI async PostgreSQL pooling",
        keywords=["FastAPI", "PostgreSQL", "latency"],
        reference_text=text,
    )
    assert rel.status == "computed"
    assert rel.score is not None and rel.score > 0.8

    read_en = compute_readability(text, language="en")
    assert read_en.status == "computed"
    assert read_en.score is not None

    # Non-English content explicitly declines English Flesch readability formula
    read_fr = compute_readability("Bonjour le monde avec FastAPI et PostgreSQL.", language="fr")
    assert read_fr.status == "unavailable"

    div = compute_corpus_diversity(
        [
            "FastAPI async PostgreSQL pooling improves API latency.",
            "Team engineering reviews foster clear technical architecture decisions.",
        ]
    )
    assert div.status == "computed"
    assert div.score is not None and 0.0 <= div.score <= 1.0

    perf = summarize_performance(
        [
            GenerationTelemetrySample(
                latency_ms=48,
                retrieval_latency_ms=12,
                prompt_tokens=120,
                completion_tokens=45,
                total_tokens=165,
            )
        ],
        settings=settings,
    )
    assert perf.subscores["avg_latency_ms"] == 48.0
    assert perf.subscores["total_tokens"] == 165.0
    assert perf.subscores.get("estimated_cost_usd") is None


# ---------------------------------------------------------------------------
# 2. Evaluation Datasets, Opt-in Reference Rules & Ownership Tests
# ---------------------------------------------------------------------------


def test_evaluation_dataset_creation_stage7_import_and_isolation(tmp_path: Path) -> None:
    client, _settings, ds_dir = _make_eval_app(tmp_path)
    with client:
        _ensure_tables(client)

        assert client.get("/api/v1/evaluations/capabilities").status_code == 401
        assert client.get("/api/v1/evaluations/datasets").status_code == 401
        assert client.get("/api/v1/evaluations/runs").status_code == 401

        owner = _register_headers(client, "eval_owner@postpilot.ai")
        intruder = _register_headers(client, "eval_intruder@postpilot.ai")

        # Capabilities reflect unconfigured LLM & absent local LoRA honestly
        cap = client.get("/api/v1/evaluations/capabilities", headers=owner)
        assert cap.status_code == 200
        methods_by_id = {m["method"]: m for m in cap.json()["methods"]}
        assert methods_by_id["local_lora"]["available"] is False
        metrics_by_id = {m["metric"]: m for m in cap.json()["metrics"]}
        assert metrics_by_id["bert_score"]["available"] is False
        assert cap.json()["cost_estimation_enabled"] is False

        # Manual dataset handles duplicates & short invalid prompt exclusion cleanly
        manual = client.post(
            "/api/v1/evaluations/datasets",
            headers=owner,
            json={
                "name": "Manual Benchmark Set",
                "examples": [
                    {
                        "prompt_text": "Write a post about FastAPI async pooling",
                        "topic": "FastAPI PostgreSQL",
                        "reference_post": "FastAPI async PostgreSQL pooling keeps tail latency low.",
                    },
                    {
                        "prompt_text": "Write a post about FastAPI async pooling",
                        "topic": "FastAPI PostgreSQL",
                        "reference_post": "FastAPI async PostgreSQL pooling keeps tail latency low.",
                    },
                    {
                        "prompt_text": "Short",
                        "topic": "Too short",
                    },
                ],
            },
        )
        assert manual.status_code == 201
        ds_info = manual.json()["dataset"]
        assert ds_info["duplicates_removed"] == 1
        assert ds_info["eligible_examples"] == 1
        assert ds_info["excluded_examples"] == 1
        assert ds_info["reference_count"] == 1
        eval_ds_id = ds_info["id"]
        assert str(ds_dir) not in manual.text

        # Cross-user access rejected with 403
        assert (
            client.get(f"/api/v1/evaluations/datasets/{eval_ds_id}", headers=intruder).status_code
            == 403
        )
        assert (
            client.delete(
                f"/api/v1/evaluations/datasets/{eval_ds_id}", headers=intruder
            ).status_code
            == 403
        )

        # Stage 7 import defaults treat_stage7_content_as_reference=False (no fabricated refs!)
        stage7_id = _upload_stage7_csv(client, owner)
        imported_default = client.post(
            "/api/v1/evaluations/datasets",
            headers=owner,
            json={
                "name": "Stage 7 Split Without Refs",
                "source_dataset_id": stage7_id,
                "split_seed": 42,
                "split_ratio": 0.4,
            },
        )
        assert imported_default.status_code == 201
        imp_ds = imported_default.json()["dataset"]
        assert imp_ds["source_dataset_id"] == stage7_id
        assert imp_ds["split_seed"] == 42
        assert imp_ds["reference_count"] == 0
        assert imp_ds["has_references"] is False

        # Explicit opt-in populates reference_post cleanly
        imported_with_refs = client.post(
            "/api/v1/evaluations/datasets",
            headers=owner,
            json={
                "name": "Stage 7 Split Explicit Refs",
                "source_dataset_id": stage7_id,
                "split_seed": 42,
                "split_ratio": 0.4,
                "treat_stage7_content_as_reference": True,
            },
        )
        assert imported_with_refs.status_code == 201
        assert imported_with_refs.json()["dataset"]["reference_count"] == 2
        assert imported_with_refs.json()["dataset"]["has_references"] is True


# ---------------------------------------------------------------------------
# 3. Evaluation Runs, RAG Comparison, Partial Failure, LoRA & Human Reviews
# ---------------------------------------------------------------------------


def test_evaluation_run_comparison_partial_failure_lora_and_human_review(tmp_path: Path) -> None:
    provider = _TestAIProvider()
    embedder = _MockEmbedder()
    client, _settings, _ds_dir = _make_eval_app(
        tmp_path,
        provider=provider,
        embedder=embedder,
        lora_generator=_MockLoRAGenerator(),
    )
    with client:
        _ensure_tables(client)
        owner = _register_headers(client, "runner@postpilot.ai")
        intruder = _register_headers(client, "other_reviewer@postpilot.ai")

        # Upload and FAISS-index Stage 7 dataset for RAG + Few-Shot
        stage7_id = _upload_stage7_csv(client, owner)
        idx_resp = client.post(f"/api/v1/rag/datasets/{stage7_id}/index", headers=owner)
        assert idx_resp.status_code == 200

        async def _seed_verified_adapter() -> str:
            async with client.app.state.db.session_factory() as db:
                from sqlalchemy import select
                from app.models.user import User

                u = (await db.execute(select(User).where(User.email == "runner@postpilot.ai"))).scalar_one()
                job = FineTuningJob(
                    user_id=u.id,
                    source_dataset_id=uuid.UUID(stage7_id),
                    job_name="Mock LoRA Job",
                    method="lora",
                    base_model="Qwen/Qwen2.5-3B-Instruct",
                    status="completed",
                    dataset_stats={"train": 4, "val": 1},
                    config_json={"r": 8},
                    hardware_snapshot={"cuda_available": True},
                    metrics_json={"train_loss": 0.42},
                )
                db.add(job)
                await db.flush()
                adapter_uuid = uuid.uuid4()
                storage_key = f"{u.id}/{adapter_uuid}"
                adp_dir = tmp_path / "adapter_storage" / str(u.id) / str(adapter_uuid)
                adp_dir.mkdir(parents=True, exist_ok=True)
                (adp_dir / "adapter_config.json").write_text('{"r": 8}', encoding="utf-8")
                (adp_dir / "adapter_model.safetensors").write_bytes(b"SAFETENSORS_TEST_STUB")
                adapter = FineTunedAdapter(
                    id=adapter_uuid,
                    user_id=u.id,
                    job_id=job.id,
                    source_dataset_id=uuid.UUID(stage7_id),
                    name="Practitioner LoRA v1",
                    base_model="Qwen/Qwen2.5-3B-Instruct",
                    method="lora",
                    status="ready",
                    storage_key=storage_key,
                    config_json={"r": 8},
                    compatibility_json={"artifact_verified": True},
                    training_metrics={"train_loss": 0.42},
                )
                db.add(adapter)
                await db.commit()
                await db.refresh(adapter)
                return str(adapter.id)

        adapter_id = asyncio.run(_seed_verified_adapter())

        # Create evaluation dataset with explicit reference post
        eval_ds = client.post(
            "/api/v1/evaluations/datasets",
            headers=owner,
            json={
                "name": "3-Arm Controlled Eval",
                "examples": [
                    {
                        "prompt_text": "Write about FastAPI async PostgreSQL connection pooling latency",
                        "topic": "FastAPI PostgreSQL",
                        "keywords": ["FastAPI", "PostgreSQL", "latency"],
                        "reference_post": "FastAPI async connection pools cut PostgreSQL p95 latency cleanly.",
                    },
                    {
                        "prompt_text": "Write about PostgreSQL query indexing discipline for backend APIs",
                        "topic": "PostgreSQL Indexing",
                        "keywords": ["PostgreSQL", "API"],
                        "reference_post": "Explicit PostgreSQL indexes keep backend API queries predictable.",
                    },
                ],
            },
        )
        assert eval_ds.status_code == 201
        eval_ds_id = eval_ds.json()["dataset"]["id"]

        # Validate configuration
        val_resp = client.post(
            "/api/v1/evaluations/config/validate",
            headers=owner,
            json={
                "evaluation_dataset_id": eval_ds_id,
                "methods": ["standard_llm", "rag_few_shot", "local_lora"],
                "metrics": ["bleu", "rouge", "bert_score", "semantic_similarity", "relevance", "readability", "diversity", "performance"],
                "rag_dataset_ids": [stage7_id],
                "adapter_id": adapter_id,
                "sample_limit": 2,
            },
        )
        assert val_resp.status_code == 200
        val_data = val_resp.json()
        assert val_data["valid"] is True
        assert set(val_data["runnable_methods"]) == {"standard_llm", "rag_few_shot", "local_lora"}
        assert "bert_score" in val_data["unavailable_metrics"]

        # Execute full 3-arm comparison run
        run_resp = client.post(
            "/api/v1/evaluations/runs",
            headers=owner,
            json={
                "run_name": "Full 3-Arm Benchmark",
                "evaluation_dataset_id": eval_ds_id,
                "methods": ["standard_llm", "rag_few_shot", "local_lora"],
                "metrics": ["bleu", "rouge", "semantic_similarity", "relevance", "readability", "diversity", "performance"],
                "rag_dataset_ids": [stage7_id],
                "adapter_id": adapter_id,
                "sample_limit": 2,
            },
        )
        assert run_resp.status_code == 201
        run_body = run_resp.json()
        run_id = run_body["run"]["id"]
        assert run_body["run"]["status"] == "completed"
        assert run_body["run"]["examples_succeeded"] == 6
        assert run_body["run"]["examples_failed"] == 0
        # No fabricated costs
        for item in run_body["results"]:
            assert item["estimated_cost_usd"] is None

        # Compare endpoint verifies comparable=True across aligned prompts
        cmp_resp = client.post(
            "/api/v1/evaluations/compare",
            headers=owner,
            json={"run_id": run_id},
        )
        assert cmp_resp.status_code == 200
        cmp_body = cmp_resp.json()
        assert cmp_body["comparable"] is True
        assert len(cmp_body["method_summaries"]) == 3
        assert len(cmp_body["aligned_examples"]) == 2

        # Human 1-5 review validation (out-of-range rejected) & persistence
        first_result_id = run_body["results"][0]["id"]
        bad_rev = client.post(
            f"/api/v1/evaluations/results/{first_result_id}/reviews",
            headers=owner,
            json={
                "relevance": 6,
                "readability": 4,
                "professional_tone": 4,
                "engagement_potential": 4,
                "originality": 4,
                "overall_quality": 4,
            },
        )
        assert bad_rev.status_code == 422

        # Intruder cannot review or read owner's result
        assert (
            client.post(
                f"/api/v1/evaluations/results/{first_result_id}/reviews",
                headers=intruder,
                json={
                    "relevance": 4,
                    "readability": 4,
                    "professional_tone": 4,
                    "engagement_potential": 4,
                    "originality": 4,
                    "overall_quality": 4,
                },
            ).status_code
            == 403
        )

        good_rev = client.post(
            f"/api/v1/evaluations/results/{first_result_id}/reviews",
            headers=owner,
            json={
                "relevance": 5,
                "readability": 4,
                "professional_tone": 5,
                "engagement_potential": 4,
                "originality": 4,
                "overall_quality": 5,
                "comment": "Crisp database lesson with concrete takeaway.",
            },
        )
        assert good_rev.status_code == 201
        rev_list = client.get(
            f"/api/v1/evaluations/results/{first_result_id}/reviews",
            headers=owner,
        )
        assert rev_list.status_code == 200
        assert rev_list.json()["count"] == 1
        assert rev_list.json()["dimension_averages"]["overall_quality"] == 5.0

        # Verify compare response aggregates human review averages
        cmp_after = client.post(
            "/api/v1/evaluations/compare",
            headers=owner,
            json={"run_id": run_id},
        )
        reviewed_summary = next(
            m for m in cmp_after.json()["method_summaries"] if m["human_review_count"] == 1
        )
        assert reviewed_summary["human_review_averages"]["overall_quality"] == 5.0

        # Cancel endpoint marks an in-flight/queued run cancelled cleanly
        async def _seed_queued_run() -> str:
            async with client.app.state.db.session_factory() as db:
                from sqlalchemy import select
                from app.models.user import User

                u = (await db.execute(select(User).where(User.email == "runner@postpilot.ai"))).scalar_one()
                r = EvaluationRun(
                    user_id=u.id,
                    evaluation_dataset_id=uuid.UUID(eval_ds_id),
                    run_name="Pending Cancel Test",
                    status="running",
                    selected_methods=["standard_llm"],
                    selected_metrics=["relevance"],
                    config_json={},
                    examples_total=1,
                    examples_processed=0,
                    examples_succeeded=0,
                    examples_failed=0,
                    metrics_summary={},
                    provenance_json={},
                    started_at=datetime.now(timezone.utc),
                )
                db.add(r)
                await db.commit()
                await db.refresh(r)
                return str(r.id)

        queued_id = asyncio.run(_seed_queued_run())
        cancel_resp = client.post(f"/api/v1/evaluations/runs/{queued_id}/cancel", headers=owner)
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["status"] == "cancelled"


def test_evaluation_partial_failure_recording(tmp_path: Path) -> None:
    provider = _TestAIProvider(fail_on_substring="OUTAGE_TRIGGER")
    client, _settings, _ds_dir = _make_eval_app(tmp_path, provider=provider)
    with client:
        _ensure_tables(client)
        owner = _register_headers(client, "partial@postpilot.ai")

        ds = client.post(
            "/api/v1/evaluations/datasets",
            headers=owner,
            json={
                "name": "Partial Failure Dataset",
                "examples": [
                    {"prompt_text": "Write a post about FastAPI health checks"},
                    {"prompt_text": "Trigger OUTAGE_TRIGGER cleanly on second example"},
                ],
            },
        )
        assert ds.status_code == 201
        ds_id = ds.json()["dataset"]["id"]

        run = client.post(
            "/api/v1/evaluations/runs",
            headers=owner,
            json={
                "run_name": "Partial Failure Verification",
                "evaluation_dataset_id": ds_id,
                "methods": ["standard_llm"],
                "metrics": ["relevance", "performance"],
                "sample_limit": 2,
            },
        )
        assert run.status_code == 201
        data = run.json()
        assert data["run"]["status"] == "partially_completed"
        assert data["run"]["examples_succeeded"] == 1
        assert data["run"]["examples_failed"] == 1

        # Comparability check flags failed partial coverage honestly
        cmp_resp = client.post(
            "/api/v1/evaluations/compare",
            headers=owner,
            json={"run_id": data["run"]["id"]},
        )
        assert cmp_resp.status_code == 200
        assert cmp_resp.json()["comparable"] is False
        assert cmp_resp.json()["winner_declaration"] is None
