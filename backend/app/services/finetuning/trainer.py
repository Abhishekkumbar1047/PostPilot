"""Pluggable trainer abstraction isolating GPU SFT execution from FastAPI handlers."""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.exceptions import ServiceUnavailableError
from app.services.finetuning.dataset_preparation import PreparedSFTExample


@dataclass(slots=True)
class TrainerExecutionOutcome:
    """Verified outcome emitted ONLY by a real/test-injected trainer run."""

    metrics: dict[str, Any] = field(default_factory=dict)
    compatibility: dict[str, Any] = field(default_factory=dict)
    completed: bool = True


class BaseFineTuningTrainer(ABC):
    """Abstract SFT trainer interface enabling external GPU workers and clean test doubles."""

    @abstractmethod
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
        """Execute training synchronously inside a worker and save real PEFT artifacts to `output_dir`."""


class ExternalGPUTrainerRunner(BaseFineTuningTrainer):
    """Default trainer failing closed on unequipped local hosts without fabricating runs."""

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
        raise ServiceUnavailableError(
            "In-process LoRA/QLoRA GPU training is deferred to an external CUDA GPU runtime; "
            "no pretrained model download or training executed on this host.",
            error_code="TRAINING_HARDWARE_UNAVAILABLE",
        )
