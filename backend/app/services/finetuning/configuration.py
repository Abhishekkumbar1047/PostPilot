"""LoRA and QLoRA configuration validation & hardware compatibility checking."""

from __future__ import annotations

from typing import Any

from app.schemas.finetuning import (
    ConfigValidationResponse,
    FineTuningConfigValidateRequest,
    HardwareCapabilitiesResponse,
    QLoRAConfigSchema,
)
from app.services.finetuning.base import KNOWN_BASE_MODELS


def validate_finetuning_configuration(
    request: FineTuningConfigValidateRequest,
    capabilities: HardwareCapabilitiesResponse,
) -> ConfigValidationResponse:
    """Validate LoRA/QLoRA hyperparameters and cross-check hardware compatibility."""
    lora = request.lora_config
    warnings: list[str] = []
    errors: list[str] = []

    profile = KNOWN_BASE_MODELS.get(lora.base_model)
    if profile is None:
        warnings.append(
            f"Base model '{lora.base_model}' is outside the pre-verified registry; confirm target_modules {lora.target_modules} match its transformer layer names before GPU launch."
        )
    else:
        if profile.gated_license:
            warnings.append(
                f"Base model '{lora.base_model}' may require an authorized HF_TOKEN and accepted license agreement in the external GPU runtime."
            )
        unknown_modules = [
            m for m in lora.target_modules if m not in profile.default_target_modules
        ]
        if unknown_modules:
            warnings.append(
                f"Custom target modules {unknown_modules} differ from verified {profile.architecture_family} modules {list(profile.default_target_modules)}."
            )
        if request.method == "qlora" and capabilities.gpu_memory_gb is not None:
            if capabilities.gpu_memory_gb < profile.min_vram_qlora_gb:
                errors.append(
                    f"Detected VRAM ({capabilities.gpu_memory_gb:.1f} GB) is below recommended {profile.min_vram_qlora_gb:.1f} GB for QLoRA on {lora.base_model}."
                )
        elif request.method == "lora" and capabilities.gpu_memory_gb is not None:
            if capabilities.gpu_memory_gb < profile.min_vram_lora_gb:
                warnings.append(
                    f"Full precision LoRA on {lora.base_model} typically needs {profile.min_vram_lora_gb:.1f}+ GB VRAM (detected {capabilities.gpu_memory_gb:.1f} GB); consider QLoRA 4-bit."
                )

    if lora.lora_alpha < lora.r:
        warnings.append(
            f"lora_alpha ({lora.lora_alpha}) is smaller than rank r ({lora.r}); standard configurations usually set lora_alpha >= r (e.g. 2x r)."
        )

    qlora_payload: dict[str, Any] | None = None
    if request.method == "qlora":
        qlora_cfg = request.qlora_config or QLoRAConfigSchema()
        qlora_payload = qlora_cfg.model_dump(mode="json")
        if not capabilities.qlora_supported:
            errors.append(
                "Current runtime does not support QLoRA execution (requires CUDA GPU, bitsandbytes, peft, trl, and accelerate)."
            )
        if qlora_cfg.bnb_4bit_compute_dtype == "bfloat16" and capabilities.cuda_available:
            warnings.append(
                "Ensure the target GPU architecture supports bfloat16 (Ampere / Ada / Hopper or newer); otherwise switch compute_dtype to float16."
            )
    else:
        if request.qlora_config is not None:
            warnings.append(
                "qlora_config was provided alongside method='lora' and will be ignored unless method is set to 'qlora'."
            )
        if not capabilities.lora_supported:
            errors.append(
                "Current runtime does not support LoRA execution (CPU-only / missing peft, trl, or accelerate)."
            )

    normalized_config: dict[str, Any] = {
        "method": request.method,
        "lora": lora.model_dump(mode="json"),
        "qlora": qlora_payload,
        "effective_batch_size": lora.batch_size * lora.gradient_accumulation_steps,
    }

    compatible = len(errors) == 0
    blocking_reason = errors[0] if errors else None

    return ConfigValidationResponse(
        valid_schema=True,
        compatible_with_current_hardware=compatible,
        method=request.method,
        normalized_config=normalized_config,
        warnings=warnings,
        errors=errors,
        blocking_reason=blocking_reason,
    )
