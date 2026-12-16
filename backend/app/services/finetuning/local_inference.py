"""Stage 9 local fine-tuned model generation abstraction (`BaseLocalLoRAGenerator`)."""

from __future__ import annotations

import importlib.util
from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError

if TYPE_CHECKING:
    from app.models.finetuning import FineTunedAdapter
    from app.services.ai.base import ProviderGenerationRequest, ProviderGenerationResult


class BaseLocalLoRAGenerator(ABC):
    """Abstract local PEFT adapter inference contract allowing safe CPU testing."""

    @abstractmethod
    async def generate_with_adapter(
        self,
        *,
        adapter: FineTunedAdapter,
        adapter_dir: Path,
        request: ProviderGenerationRequest,
        settings: Settings,
    ) -> ProviderGenerationResult:
        """Generate text locally from a verified adapter directory without calling cloud APIs."""


class DefaultLocalLoRAGenerator(BaseLocalLoRAGenerator):
    """Fails closed unless optional PEFT/Transformers GPU inference dependencies are installed."""

    async def generate_with_adapter(
        self,
        *,
        adapter: FineTunedAdapter,
        adapter_dir: Path,
        request: ProviderGenerationRequest,
        settings: Settings,
    ) -> ProviderGenerationResult:
        missing = [
            pkg
            for pkg in ("torch", "transformers", "peft")
            if importlib.util.find_spec(pkg) is None
        ]
        if missing:
            raise ServiceUnavailableError(
                f"Local PEFT inference requires optional packages ({', '.join(missing)}) not installed in this CPU environment.",
                error_code="FINE_TUNED_MODEL_UNAVAILABLE",
            )
        raise ServiceUnavailableError(
            "Local base model + LoRA inference runtime is disabled on CPU-only development hosts to prevent downloading large pretrained weights.",
            error_code="FINE_TUNED_MODEL_UNAVAILABLE",
        )
