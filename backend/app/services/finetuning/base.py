"""Shared Stage 9 constants, known base model profiles, and containment helpers."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core.exceptions import ForbiddenError


@dataclass(frozen=True, slots=True)
class BaseModelProfile:
    """Reference compatibility metadata for documented open-weight instruction models."""

    model_id: str
    architecture_family: str
    default_target_modules: tuple[str, ...]
    min_vram_qlora_gb: float
    min_vram_lora_gb: float
    gated_license: bool = False


KNOWN_BASE_MODELS: dict[str, BaseModelProfile] = {
    "meta-llama/Llama-3.2-3B-Instruct": BaseModelProfile(
        model_id="meta-llama/Llama-3.2-3B-Instruct",
        architecture_family="llama",
        default_target_modules=(
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ),
        min_vram_qlora_gb=6.0,
        min_vram_lora_gb=12.0,
        gated_license=True,
    ),
    "Qwen/Qwen2.5-3B-Instruct": BaseModelProfile(
        model_id="Qwen/Qwen2.5-3B-Instruct",
        architecture_family="qwen2",
        default_target_modules=(
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ),
        min_vram_qlora_gb=6.0,
        min_vram_lora_gb=12.0,
        gated_license=False,
    ),
    "meta-llama/Llama-3.1-8B-Instruct": BaseModelProfile(
        model_id="meta-llama/Llama-3.1-8B-Instruct",
        architecture_family="llama",
        default_target_modules=(
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ),
        min_vram_qlora_gb=12.0,
        min_vram_lora_gb=24.0,
        gated_license=True,
    ),
    "mistralai/Mistral-7B-Instruct-v0.3": BaseModelProfile(
        model_id="mistralai/Mistral-7B-Instruct-v0.3",
        architecture_family="mistral",
        default_target_modules=(
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ),
        min_vram_qlora_gb=12.0,
        min_vram_lora_gb=24.0,
        gated_license=False,
    ),
}

OPTIONAL_ML_PACKAGES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("transformers", ("lora", "qlora", "local_inference")),
    ("peft", ("lora", "qlora", "local_inference")),
    ("accelerate", ("lora", "qlora")),
    ("trl", ("lora", "qlora")),
    ("bitsandbytes", ("qlora",)),
    ("datasets", ("lora", "qlora")),
)


def resolve_user_scoped_dir(
    root_dir: Path, *, user_id: uuid.UUID, entity_id: uuid.UUID
) -> Path:
    """Resolve `root_dir/{user_id}/{entity_id}` with strict symlink/traversal containment."""
    resolved_root = root_dir.resolve()
    target = (resolved_root / str(user_id) / str(entity_id)).resolve()
    if not target.is_relative_to(resolved_root):
        raise ForbiddenError(
            "Invalid fine-tuning storage path.", error_code="INVALID_STORAGE_PATH"
        )
    return target
