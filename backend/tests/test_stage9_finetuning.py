"""Stage 9 tests for hardware detection, LoRA/QLoRA validation, SFT prep, jobs, adapters & isolation."""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.dependencies import (
    get_finetuning_trainer,
    get_hardware_probe,
    get_local_lora_generator,
)
from app.core.config import Settings
from app.db.base import Base
from app.main import create_application
from app.models.finetuning import FineTunedAdapter, FineTuningJob
from app.schemas.finetuning import (
    FineTuningConfigValidateRequest,
    LoRAConfigSchema,
    QLoRAConfigSchema,
)
from app.services.ai.base import ProviderGenerationRequest, ProviderGenerationResult
from app.services.finetuning.configuration import validate_finetuning_configuration
from app.services.finetuning.dataset_preparation import PreparedSFTExample
from app.services.finetuning.hardware_check import (
    BaseHardwareProbe,
    RawHardwareSnapshot,
    evaluate_capabilities,
)
from app.services.finetuning.local_inference import BaseLocalLoRAGenerator
from app.services.finetuning.trainer import BaseFineTuningTrainer, TrainerExecutionOutcome


class _MockHardwareProbe(BaseHardwareProbe):
    def __init__(self, snapshot: RawHardwareSnapshot) -> None:
        self._snapshot = snapshot

    def snapshot(self) -> RawHardwareSnapshot:
        return self._snapshot


def _cpu_snapshot(*, packages_installed: bool = False) -> RawHardwareSnapshot:
    pkgs = (
        {
            "transformers": "5.27.1",
            "peft": "0.14.0",
            "accelerate": "1.2.0",
            "trl": "0.15.0",
            "bitsandbytes": "0.45.0",
            "datasets": "3.2.0",
        }
        if packages_installed
        else {
            "transformers": "5.27.1",
            "peft": None,
            "accelerate": None,
            "trl": None,
            "bitsandbytes": None,
            "datasets": None,
        }
    )
    return RawHardwareSnapshot(
        python_version="3.13.15",
        platform_name="Windows 11",
        cpu_count=12,
        system_memory_gb=16.0,
        pytorch_available=True,
        pytorch_version="2.15.0+cpu",
        cuda_available=False,
        gpu_count=0,
        gpu_name=None,
        gpu_memory_gb=None,
        package_versions=pkgs,
    )


def _gpu_snapshot(*, vram_gb: float = 16.0, with_bnb: bool = True) -> RawHardwareSnapshot:
    return RawHardwareSnapshot(
        python_version="3.13.15",
        platform_name="Linux 6.8",
        cpu_count=16,
        system_memory_gb=64.0,
        pytorch_available=True,
        pytorch_version="2.6.0+cu124",
        cuda_available=True,
        gpu_count=1,
        gpu_name="NVIDIA RTX 4090",
        gpu_memory_gb=vram_gb,
        package_versions={
            "transformers": "5.27.1",
            "peft": "0.14.0",
            "accelerate": "1.2.0",
            "trl": "0.15.0",
            "bitsandbytes": "0.45.0" if with_bnb else None,
            "datasets": "3.2.0",
        },
    )


class _FakeSuccessfulTrainer(BaseFineTuningTrainer):
    def __init__(self, *, create_weights: bool = True) -> None:
        self.create_weights = create_weights
        self.calls = 0

    def run_training(
        self,
        *,
        job_id: uuid.UUID,
        adapter_id: uuid.UUID,
        method: str,
        base_model: str,
        config: dict[str, Any],
        train_examples: list[PreparedSFTExample],
        val_examples: list[PreparedSFTExample],
        output_dir: Path,
    ) -> TrainerExecutionOutcome:
        self.calls += 1
        if self.create_weights:
            (output_dir / "adapter_config.json").write_text(
                json.dumps({"base_model_name_or_path": base_model, "peft_type": "LORA"}),
                encoding="utf-8",
            )
            (output_dir / "adapter_model.safetensors").write_bytes(b"MOCK_SAFETENSORS_HEADER")
        return TrainerExecutionOutcome(
            metrics={"train_loss": 1.12, "val_loss": 1.18, "epochs_completed": 1},
            compatibility={"peft_format": "peft_v1"},
            completed=True,
        )


class _FakeLocalGenerator(BaseLocalLoRAGenerator):
    def __init__(self) -> None:
        self.calls = 0

    async def generate_with_adapter(
        self,
        *,
        adapter: FineTunedAdapter,
        adapter_dir: Path,
        request: ProviderGenerationRequest,
        settings: Settings,
    ) -> ProviderGenerationResult:
        self.calls += 1
        return ProviderGenerationResult(
            provider="local_peft",
            model=adapter.base_model,
            raw_text=json.dumps(
                {
                    "hook": "Fine-tuned adapters preserve crisp practitioner tone.",
                    "content": "Fine-tuned adapters preserve crisp practitioner tone.\n\nNo prompt few-shots needed.\n\nWhat do you test before shipping?",
                    "hashtags": ["#LoRA", "#LLM"],
                    "call_to_action": "What do you test before shipping?",
                }
            ),
            latency_ms=42,
            prompt_tokens=110,
            completion_tokens=45,
        )


def _make_finetuning_app(
    tmp_path: Path,
    *,
    probe: BaseHardwareProbe | None = None,
    trainer: BaseFineTuningTrainer | None = None,
    local_generator: BaseLocalLoRAGenerator | None = None,
) -> tuple[TestClient, Settings, Path, Path]:
    db_file = tmp_path / f"stage9_{uuid.uuid4().hex[:8]}.db"
    ft_dir = tmp_path / "ft_storage"
    adapter_dir = tmp_path / "adapter_storage"
    ds_dir = tmp_path / "dataset_storage"
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        SECRET_KEY="stage9-test-jwt-secret-key-at-least-32-chars",
        DATABASE_URL=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        DATASET_STORAGE_DIR=str(ds_dir),
        FINETUNING_STORAGE_DIR=str(ft_dir),
        FINETUNING_ADAPTER_STORAGE_DIR=str(adapter_dir),
    )
    app = create_application(settings=settings)
    if probe is not None:
        app.dependency_overrides[get_hardware_probe] = lambda: probe
    if trainer is not None:
        app.dependency_overrides[get_finetuning_trainer] = lambda: trainer
    if local_generator is not None:
        app.dependency_overrides[get_local_lora_generator] = lambda: local_generator

    client = TestClient(app)
    return client, settings, ft_dir, adapter_dir


def _ensure_tables(client: TestClient) -> None:
    async def _create() -> None:
        async with client.app.state.db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_create())


def _register_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Stage9 User",
            "password": "StrongPassword123",
        },
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['tokens']['access_token']}"}


def _upload_csv(client: TestClient, headers: dict[str, str], rows: list[str]) -> str:
    csv_text = "content,topic,tone,audience,hashtags\n" + "\n".join(rows)
    resp = client.post(
        "/api/v1/datasets/upload",
        headers=headers,
        data={"name": "SFT Corpus"},
        files={"file": ("sft.csv", csv_text.encode("utf-8"), "text/csv")},
    )
    assert resp.status_code == 201
    return str(resp.json()["id"])


# ---------------------------------------------------------------------------
# 1. Hardware Detection & Configuration Unit Tests
# ---------------------------------------------------------------------------


def test_hardware_detection_distinguishes_cpu_missing_deps_vram_and_ready() -> None:
    settings = Settings(_env_file=None)

    # Real local probe must run cleanly without downloads or GPU
    live_caps = evaluate_capabilities(settings)
    assert live_caps.cpu_available is True
    assert live_caps.cpu_count >= 1
    assert isinstance(live_caps.reasons, list)

    missing_deps = evaluate_capabilities(
        settings, probe=_MockHardwareProbe(_cpu_snapshot(packages_installed=False))
    )
    assert missing_deps.readiness_status == "dependencies_missing"
    assert missing_deps.lora_supported is False
    assert missing_deps.qlora_supported is False
    assert missing_deps.training_ready is False

    cpu_only = evaluate_capabilities(
        settings, probe=_MockHardwareProbe(_cpu_snapshot(packages_installed=True))
    )
    assert cpu_only.readiness_status == "cpu_only_environment"
    assert cpu_only.lora_supported is False
    assert cpu_only.qlora_supported is False

    low_vram = evaluate_capabilities(
        settings, probe=_MockHardwareProbe(_gpu_snapshot(vram_gb=2.0, with_bnb=True))
    )
    assert low_vram.readiness_status == "insufficient_gpu_memory"
    assert low_vram.training_ready is False

    no_bnb_gpu = evaluate_capabilities(
        settings, probe=_MockHardwareProbe(_gpu_snapshot(vram_gb=16.0, with_bnb=False))
    )
    assert no_bnb_gpu.lora_supported is True
    assert no_bnb_gpu.qlora_supported is False

    ready_gpu = evaluate_capabilities(
        settings, probe=_MockHardwareProbe(_gpu_snapshot(vram_gb=16.0, with_bnb=True))
    )
    assert ready_gpu.readiness_status == "training_ready"
    assert ready_gpu.lora_supported is True
    assert ready_gpu.qlora_supported is True
    assert ready_gpu.training_ready is True


def test_lora_and_qlora_configuration_validation() -> None:
    with pytest.raises(ValidationError):
        LoRAConfigSchema(r=2)  # below minimum 4
    with pytest.raises(ValidationError):
        LoRAConfigSchema(target_modules=["   "])
    with pytest.raises(ValidationError):
        QLoRAConfigSchema(load_in_4bit=False)

    settings = Settings(_env_file=None)
    cpu_caps = evaluate_capabilities(
        settings, probe=_MockHardwareProbe(_cpu_snapshot(packages_installed=False))
    )
    verdict = validate_finetuning_configuration(
        FineTuningConfigValidateRequest(
            method="qlora",
            lora_config=LoRAConfigSchema(base_model="custom/MyModel-7B", lora_alpha=8, r=16),
            qlora_config=QLoRAConfigSchema(),
        ),
        cpu_caps,
    )
    assert verdict.valid_schema is True
    assert verdict.compatible_with_current_hardware is False
    assert verdict.blocking_reason is not None
    assert any("outside the pre-verified registry" in w for w in verdict.warnings)
    assert any("lora_alpha (8) is smaller than rank r (16)" in w for w in verdict.warnings)


# ---------------------------------------------------------------------------
# 2. API & Pipeline Tests: SFT Preparation, Ownership, CPU Reject, GPU Mock, Local LoRA
# ---------------------------------------------------------------------------


def test_finetuning_auth_preparation_and_cpu_job_rejection(tmp_path: Path) -> None:
    client, _settings, ft_dir, _adapter_dir = _make_finetuning_app(
        tmp_path, probe=_MockHardwareProbe(_cpu_snapshot(packages_installed=False))
    )
    with client:
        _ensure_tables(client)

        # Strict 401 authentication gates
        assert client.get("/api/v1/finetuning/capabilities").status_code == 401
        assert client.get("/api/v1/finetuning/jobs").status_code == 401
        assert client.get("/api/v1/finetuning/adapters").status_code == 401

        owner_headers = _register_headers(client, "ft_owner@postpilot.ai")
        intruder_headers = _register_headers(client, "ft_intruder@postpilot.ai")

        cap_resp = client.get("/api/v1/finetuning/capabilities", headers=owner_headers)
        assert cap_resp.status_code == 200
        assert cap_resp.json()["training_ready"] is False

        # Dataset with insufficient examples (<2 valid) returns insufficient_examples cleanly
        small_ds = _upload_csv(
            client,
            owner_headers,
            ['"Too short",Eng,pro,Dev,"#A"', '"Only one valid post long enough for SFT.",Eng,pro,Dev,"#A"'],
        )
        small_prep = client.get(
            f"/api/v1/finetuning/datasets/{small_ds}/preview", headers=owner_headers
        )
        assert small_prep.status_code == 200
        assert small_prep.json()["preparation_status"] == "insufficient_examples"

        # Valid 5-row dataset prepares leakage-free deterministic splits
        valid_rows = [
            f'"Engineering insight #{i}: always benchmark database indexes cleanly.",Database,educational,Developers,"#SQL"'
            for i in range(1, 6)
        ]
        ds_id = _upload_csv(client, owner_headers, valid_rows)

        # Intruder cannot prepare or preview Owner's dataset
        assert (
            client.get(
                f"/api/v1/finetuning/datasets/{ds_id}/preview", headers=intruder_headers
            ).status_code
            == 403
        )

        prep_a = client.post(
            "/api/v1/finetuning/datasets/prepare",
            headers=owner_headers,
            json={"dataset_id": ds_id, "val_ratio": 0.2, "seed": 99, "save_splits": True},
        )
        assert prep_a.status_code == 200
        body_a = prep_a.json()
        assert body_a["preparation_status"] == "ready"
        assert body_a["eligible_records"] == 5
        assert body_a["train_count"] == 4
        assert body_a["val_count"] == 1
        assert body_a["splits_persisted"] is True
        # No raw filesystem paths leak in preparation API response
        assert str(ft_dir) not in prep_a.text

        # Launching a job on CPU-only host fails safely and never creates a fake completed job
        job_fail = client.post(
            "/api/v1/finetuning/jobs",
            headers=owner_headers,
            json={"job_name": "CPU Blocked Run", "dataset_id": ds_id, "method": "qlora"},
        )
        assert job_fail.status_code == 503
        assert job_fail.json()["error_code"] == "TRAINING_HARDWARE_UNAVAILABLE"

        jobs_after = client.get("/api/v1/finetuning/jobs", headers=owner_headers)
        assert jobs_after.status_code == 200
        assert jobs_after.json() == []

        # Local LoRA generation fails transparently when no trained adapter exists
        no_adapter_gen = client.post(
            "/api/v1/generate/single",
            headers=owner_headers,
            json={
                "topic": "FastAPI tuning",
                "target_audience": "Developers",
                "generation_mode": "local_lora",
            },
        )
        assert no_adapter_gen.status_code == 503
        assert no_adapter_gen.json()["error_code"] == "FINE_TUNED_MODEL_UNAVAILABLE"


def test_gpu_mock_training_adapter_lifecycle_ownership_and_generation(tmp_path: Path) -> None:
    trainer = _FakeSuccessfulTrainer(create_weights=True)
    local_gen = _FakeLocalGenerator()
    client, _settings, _ft_dir, adapter_dir = _make_finetuning_app(
        tmp_path,
        probe=_MockHardwareProbe(_gpu_snapshot(vram_gb=16.0, with_bnb=True)),
        trainer=trainer,
        local_generator=local_gen,
    )
    with client:
        _ensure_tables(client)
        owner_headers = _register_headers(client, "gpu_owner@postpilot.ai")
        intruder_headers = _register_headers(client, "gpu_intruder@postpilot.ai")

        ds_id = _upload_csv(
            client,
            owner_headers,
            [
                '"Async worker pools thrive when sized conservatively per CPU core.",Backend,professional,Developers,"#FastAPI"',
                '"PostgreSQL vacuum tuning reduces bloat and stabilizes P99 query times.",Database,educational,Developers,"#PostgreSQL"',
                '"Structured logs with request IDs turn outages into 5-minute fixes.",DevOps,conversational,Engineers,"#Observability"',
                '"Small PRs build shared mental models faster than monolith diffs.",Leadership,inspirational,Managers,"#Engineering"',
            ],
        )

        job_resp = client.post(
            "/api/v1/finetuning/jobs",
            headers=owner_headers,
            json={
                "job_name": "LinkedIn 3B LoRA",
                "dataset_id": ds_id,
                "method": "lora",
                "lora_config": {"base_model": "Qwen/Qwen2.5-3B-Instruct", "epochs": 2},
            },
        )
        assert job_resp.status_code == 201
        job = job_resp.json()
        assert job["status"] == "completed"
        assert trainer.calls == 1

        # Completed jobs cannot be cancelled
        cancel_done = client.post(
            f"/api/v1/finetuning/jobs/{job['id']}/cancel", headers=owner_headers
        )
        assert cancel_done.status_code == 400
        assert cancel_done.json()["error_code"] == "JOB_NOT_CANCELLABLE"

        # Seed a queued job to verify cancellation & cross-user isolation
        async def _seed_queued_job() -> str:
            async for session in client.app.state.db.session():
                qjob = FineTuningJob(
                    user_id=uuid.UUID(job["user_id"]),
                    source_dataset_id=uuid.UUID(ds_id),
                    job_name="Queued Job",
                    method="lora",
                    base_model="Qwen/Qwen2.5-3B-Instruct",
                    status="queued",
                    dataset_stats={},
                    config_json={},
                    hardware_snapshot={},
                )
                session.add(qjob)
                await session.commit()
                await session.refresh(qjob)
                return str(qjob.id)
            raise RuntimeError("Failed yielding session")

        queued_id = asyncio.run(_seed_queued_job())
        assert (
            client.post(
                f"/api/v1/finetuning/jobs/{queued_id}/cancel", headers=intruder_headers
            ).status_code
            == 403
        )
        cancelled = client.post(
            f"/api/v1/finetuning/jobs/{queued_id}/cancel", headers=owner_headers
        )
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelled"

        # Adapter listing verifies real weights on disk & hides filesystem path
        adapters_resp = client.get("/api/v1/finetuning/adapters", headers=owner_headers)
        assert adapters_resp.status_code == 200
        adapters = adapters_resp.json()
        assert len(adapters) == 1
        adapter = adapters[0]
        assert adapter["artifact_verified"] is True
        assert "storage_key" not in adapter
        assert str(adapter_dir) not in adapters_resp.text

        # Intruder cannot read, delete, or generate with owner's adapter
        assert (
            client.get(
                f"/api/v1/finetuning/adapters/{adapter['id']}", headers=intruder_headers
            ).status_code
            == 403
        )
        assert (
            client.delete(
                f"/api/v1/finetuning/adapters/{adapter['id']}", headers=intruder_headers
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/generate/single",
                headers=intruder_headers,
                json={
                    "topic": "LoRA isolation test",
                    "target_audience": "Developers",
                    "generation_mode": "local_lora",
                    "adapter_id": adapter["id"],
                },
            ).status_code
            == 403
        )

        # Owner generates cleanly with ready verified adapter
        gen_resp = client.post(
            "/api/v1/generate/single",
            headers=owner_headers,
            json={
                "topic": "Fine-tuned style consistency",
                "target_audience": "Developers",
                "generation_mode": "local_lora",
                "adapter_id": adapter["id"],
            },
        )
        assert gen_resp.status_code == 201
        gen_data = gen_resp.json()
        assert gen_data["provider"] == "local_peft"
        assert gen_data["generation_metadata"]["generation_mode"] == "local_lora"
        assert gen_data["generation_metadata"]["adapter_id"] == adapter["id"]
        assert local_gen.calls == 1

        # Deleting adapter deletes DB record and disk weight folder cleanly
        del_resp = client.delete(
            f"/api/v1/finetuning/adapters/{adapter['id']}", headers=owner_headers
        )
        assert del_resp.status_code == 200
        assert del_resp.json()["deleted"] is True
        assert list(adapter_dir.rglob("adapter_config.json")) == []
