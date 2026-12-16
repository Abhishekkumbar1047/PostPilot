"""Stage 9 optional, hardware-aware LoRA / QLoRA fine-tuning package."""

from app.services.finetuning.adapter_manager import (
    AdapterManager,
    delete_adapter_artifacts_on_disk,
    verify_adapter_artifacts_on_disk,
)
from app.services.finetuning.configuration import validate_finetuning_configuration
from app.services.finetuning.dataset_preparation import FineTuningDatasetPreparer
from app.services.finetuning.hardware_check import (
    BaseHardwareProbe,
    DefaultHardwareProbe,
    RawHardwareSnapshot,
    evaluate_capabilities,
)
from app.services.finetuning.trainer import BaseFineTuningTrainer, ExternalGPUTrainerRunner
from app.services.finetuning.training_manager import TrainingManager

__all__ = [
    "AdapterManager",
    "BaseFineTuningTrainer",
    "BaseHardwareProbe",
    "DefaultHardwareProbe",
    "ExternalGPUTrainerRunner",
    "FineTuningDatasetPreparer",
    "RawHardwareSnapshot",
    "TrainingManager",
    "delete_adapter_artifacts_on_disk",
    "evaluate_capabilities",
    "validate_finetuning_configuration",
    "verify_adapter_artifacts_on_disk",
]
