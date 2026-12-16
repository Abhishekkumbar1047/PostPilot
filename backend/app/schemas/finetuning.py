"""Pydantic v2 schemas for Stage 9 LoRA/QLoRA capabilities, preparation, jobs & adapters."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

FineTuningMethod = Literal["lora", "qlora"]
QuantizationType = Literal["nf4", "fp4"]
ComputeDtype = Literal["bfloat16", "float16"]
JobStatus = Literal["queued", "running", "completed", "failed", "cancelled"]
AdapterStatus = Literal["training", "ready", "failed", "deleted"]


class DependencyStatusSchema(BaseModel):
    """Install availability of an optional ML training package."""

    name: str
    installed: bool
    version: str | None = None
    required_for: list[str] = Field(default_factory=list)


class HardwareCapabilitiesResponse(BaseModel):
    """Hardware, dependency, and training readiness report for current environment."""

    python_version: str
    platform: str
    cpu_count: int
    cpu_available: bool = True
    system_memory_gb: float | None = None
    pytorch_available: bool
    pytorch_version: str | None = None
    cuda_available: bool
    gpu_count: int = 0
    gpu_name: str | None = None
    gpu_memory_gb: float | None = None
    dependencies: dict[str, DependencyStatusSchema]
    lora_supported: bool
    qlora_supported: bool
    training_ready: bool
    allow_cpu_override: bool = False
    readiness_status: Literal[
        "training_ready",
        "cpu_only_environment",
        "cuda_unavailable",
        "dependencies_missing",
        "insufficient_gpu_memory",
        "unsupported_quantization",
    ]
    reasons: list[str]
    recommended_environment: str


class LoRAConfigSchema(BaseModel):
    """Validated LoRA and SFT training hyperparameters."""

    base_model: str = Field(
        default="meta-llama/Llama-3.2-3B-Instruct", min_length=3, max_length=200
    )
    r: int = Field(default=16, ge=4, le=128)
    lora_alpha: int = Field(default=32, ge=8, le=256)
    lora_dropout: float = Field(default=0.05, ge=0.0, le=0.5)
    target_modules: list[str] = Field(
        default_factory=lambda: [
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ],
        min_length=1,
        max_length=16,
    )
    learning_rate: float = Field(default=2e-4, ge=1e-6, le=1e-2)
    batch_size: int = Field(default=2, ge=1, le=64)
    gradient_accumulation_steps: int = Field(default=8, ge=1, le=64)
    epochs: int = Field(default=3, ge=1, le=20)
    max_seq_length: int = Field(default=1024, ge=128, le=4096)
    warmup_ratio: float = Field(default=0.05, ge=0.0, le=0.5)
    weight_decay: float = Field(default=0.01, ge=0.0, le=0.3)
    seed: int = Field(default=42, ge=0, le=2_147_483_647)

    @field_validator("base_model")
    @classmethod
    def clean_base_model(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or any(ch.isspace() for ch in cleaned):
            raise ValueError("base_model must be a valid model identifier without spaces.")
        return cleaned

    @field_validator("target_modules")
    @classmethod
    def normalize_target_modules(cls, modules: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in modules:
            item = raw.strip()
            if not item:
                continue
            if item not in seen:
                seen.add(item)
                cleaned.append(item)
        if not cleaned:
            raise ValueError("At least one target module must be specified.")
        return cleaned


class QLoRAConfigSchema(BaseModel):
    """4-bit quantization settings required alongside LoRA for QLoRA training."""

    load_in_4bit: bool = True
    bnb_4bit_quant_type: QuantizationType = "nf4"
    bnb_4bit_use_double_quant: bool = True
    bnb_4bit_compute_dtype: ComputeDtype = "bfloat16"

    @model_validator(mode="after")
    def require_4bit_enabled(self) -> "QLoRAConfigSchema":
        if not self.load_in_4bit:
            raise ValueError("QLoRA configuration requires load_in_4bit=True.")
        return self


class FineTuningConfigValidateRequest(BaseModel):
    """Payload to validate a LoRA or QLoRA training configuration against hardware & model specs."""

    method: FineTuningMethod = "lora"
    lora_config: LoRAConfigSchema = Field(default_factory=LoRAConfigSchema)
    qlora_config: QLoRAConfigSchema | None = None


class ConfigValidationResponse(BaseModel):
    """Detailed validation verdict separating schema correctness from hardware executability."""

    valid_schema: bool
    compatible_with_current_hardware: bool
    method: FineTuningMethod
    normalized_config: dict[str, Any]
    warnings: list[str]
    errors: list[str]
    blocking_reason: str | None = None


class PrepareFineTuningDatasetRequest(BaseModel):
    """Request to build deterministic train/val SFT splits from an owned Stage 7 dataset."""

    dataset_id: uuid.UUID
    val_ratio: float = Field(default=0.15, ge=0.05, le=0.45)
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    min_content_chars: int = Field(default=15, ge=5, le=200)
    save_splits: bool = False


class PreparedSFTExamplePreview(BaseModel):
    """Preview sample clearly separating Stage 7 record provenance from SFT prompt/completion fields."""

    source_record_id: uuid.UUID
    source_dataset_id: uuid.UUID
    source_row_number: int
    split: Literal["train", "val"]
    instruction: str
    input: str
    output: str
    original_excerpt: str


class DatasetPreparationResponse(BaseModel):
    """Statistics and sample SFT records produced from an owned dataset."""

    dataset_id: uuid.UUID
    dataset_name: str
    total_source_records: int
    eligible_records: int
    excluded_records: int
    duplicates_removed: int
    train_count: int
    val_count: int
    val_ratio: float
    seed: int
    splits_persisted: bool
    preparation_status: Literal["ready", "insufficient_examples"]
    detail: str
    sample_examples: list[PreparedSFTExamplePreview]


class CreateFineTuningJobRequest(BaseModel):
    """Request to launch an isolated LoRA/QLoRA training job when hardware permits."""

    job_name: str = Field(min_length=3, max_length=160)
    dataset_id: uuid.UUID
    method: FineTuningMethod = "lora"
    lora_config: LoRAConfigSchema = Field(default_factory=LoRAConfigSchema)
    qlora_config: QLoRAConfigSchema | None = None
    val_ratio: float = Field(default=0.15, ge=0.05, le=0.45)

    @field_validator("job_name")
    @classmethod
    def clean_job_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("job_name must contain at least 3 non-whitespace characters.")
        return cleaned


class FineTuningJobResponse(BaseModel):
    """Safe API representation of a fine-tuning job (no internal paths or credentials)."""

    id: uuid.UUID
    user_id: uuid.UUID
    source_dataset_id: uuid.UUID | None = None
    job_name: str
    method: FineTuningMethod | str
    base_model: str
    status: JobStatus | str
    dataset_stats: dict[str, Any]
    config: dict[str, Any]
    hardware_snapshot: dict[str, Any]
    metrics: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class FineTunedAdapterResponse(BaseModel):
    """Safe API representation of an owned fine-tuned adapter (never leaks disk paths)."""

    id: uuid.UUID
    user_id: uuid.UUID
    job_id: uuid.UUID | None = None
    source_dataset_id: uuid.UUID | None = None
    name: str
    method: FineTuningMethod | str
    base_model: str
    status: AdapterStatus | str
    artifact_verified: bool = False
    config: dict[str, Any]
    compatibility: dict[str, Any]
    training_metrics: dict[str, Any] | None = None
    error_message: str | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class AdapterDeleteResponse(BaseModel):
    """Response confirming deletion of an owned fine-tuned adapter record and artifacts."""

    adapter_id: uuid.UUID
    deleted: bool
    detail: str
