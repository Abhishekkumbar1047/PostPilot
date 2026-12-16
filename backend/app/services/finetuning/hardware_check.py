"""CPU-safe hardware, CUDA VRAM, and optional ML package detection for Stage 9."""

from __future__ import annotations

import ctypes
import importlib
import importlib.metadata
import importlib.util
import os
import platform
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.core.config import Settings
from app.schemas.finetuning import DependencyStatusSchema, HardwareCapabilitiesResponse
from app.services.finetuning.base import OPTIONAL_ML_PACKAGES


@dataclass(slots=True)
class RawHardwareSnapshot:
    """Raw probed facts separated cleanly from readiness classification logic."""

    python_version: str
    platform_name: str
    cpu_count: int
    system_memory_gb: float | None
    pytorch_available: bool
    pytorch_version: str | None
    cuda_available: bool
    gpu_count: int
    gpu_name: str | None
    gpu_memory_gb: float | None
    package_versions: dict[str, str | None]


def _detect_system_memory_gb() -> float | None:
    """Safely detect total physical RAM in GB without external dependencies."""
    try:
        if importlib.util.find_spec("psutil") is not None:
            psutil = importlib.import_module("psutil")
            return round(float(psutil.virtual_memory().total) / (1024**3), 2)
    except Exception:
        pass

    if os.name == "nt":
        try:
            class _MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):  # type: ignore[attr-defined]
                return round(float(stat.ullTotalPhys) / (1024**3), 2)
        except Exception:
            return None

    if hasattr(os, "sysconf"):
        try:
            pages = os.sysconf("SC_PHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            if isinstance(pages, int) and isinstance(page_size, int) and pages > 0:
                return round(float(pages * page_size) / (1024**3), 2)
        except Exception:
            return None
    return None


def _get_package_version(pkg_name: str) -> str | None:
    """Check whether `pkg_name` is importable without triggering GPU/model initialization."""
    if importlib.util.find_spec(pkg_name) is None:
        return None
    try:
        return importlib.metadata.version(pkg_name)
    except importlib.metadata.PackageNotFoundError:
        return "installed"


class BaseHardwareProbe(ABC):
    """Abstract probe allowing deterministic CPU/GPU/dependency test injection."""

    @abstractmethod
    def snapshot(self) -> RawHardwareSnapshot:
        """Capture current system, PyTorch, CUDA, and package availability facts."""


class DefaultHardwareProbe(BaseHardwareProbe):
    """Runtime probe executing strictly lightweight, non-downloading introspection."""

    def snapshot(self) -> RawHardwareSnapshot:
        py_ver = sys.version.split()[0]
        plat = f"{platform.system()} {platform.release()}".strip()
        cpus = os.cpu_count() or 1
        ram_gb = _detect_system_memory_gb()

        torch_ver = _get_package_version("torch")
        pytorch_available = torch_ver is not None
        cuda_available = False
        gpu_count = 0
        gpu_name: str | None = None
        gpu_mem_gb: float | None = None

        if pytorch_available:
            try:
                torch = importlib.import_module("torch")
                cuda_available = bool(torch.cuda.is_available())
                if cuda_available:
                    gpu_count = int(torch.cuda.device_count())
                    if gpu_count > 0:
                        props = torch.cuda.get_device_properties(0)
                        gpu_name = str(props.name)
                        gpu_mem_gb = round(float(props.total_memory) / (1024**3), 2)
            except Exception:
                cuda_available = False

        package_versions: dict[str, str | None] = {}
        for pkg_name, _ in OPTIONAL_ML_PACKAGES:
            package_versions[pkg_name] = _get_package_version(pkg_name)

        return RawHardwareSnapshot(
            python_version=py_ver,
            platform_name=plat,
            cpu_count=cpus,
            system_memory_gb=ram_gb,
            pytorch_available=pytorch_available,
            pytorch_version=torch_ver,
            cuda_available=cuda_available,
            gpu_count=gpu_count,
            gpu_name=gpu_name,
            gpu_memory_gb=gpu_mem_gb,
            package_versions=package_versions,
        )


def evaluate_capabilities(
    settings: Settings,
    *,
    probe: BaseHardwareProbe | None = None,
) -> HardwareCapabilitiesResponse:
    """Inspect environment and classify honest LoRA / QLoRA readiness."""
    raw = (probe or DefaultHardwareProbe()).snapshot()

    deps: dict[str, DependencyStatusSchema] = {}
    for pkg_name, roles in OPTIONAL_ML_PACKAGES:
        ver = raw.package_versions.get(pkg_name)
        deps[pkg_name] = DependencyStatusSchema(
            name=pkg_name,
            installed=ver is not None,
            version=ver,
            required_for=list(roles),
        )

    lora_required_pkgs = ("transformers", "peft", "accelerate", "trl", "datasets")
    missing_lora_pkgs = [p for p in lora_required_pkgs if not deps[p].installed]
    missing_qlora_pkgs = [
        p for p in (*lora_required_pkgs, "bitsandbytes") if not deps[p].installed
    ]

    reasons: list[str] = []
    has_gpu_lora = raw.cuda_available and (
        raw.gpu_memory_gb is None or raw.gpu_memory_gb >= settings.FINETUNING_MIN_VRAM_GB_LORA
    )
    has_gpu_qlora = raw.cuda_available and (
        raw.gpu_memory_gb is None or raw.gpu_memory_gb >= settings.FINETUNING_MIN_VRAM_GB_QLORA
    )

    lora_supported = (
        raw.pytorch_available
        and len(missing_lora_pkgs) == 0
        and (has_gpu_lora or settings.FINETUNING_ALLOW_CPU_TRAINING)
    )
    qlora_supported = (
        raw.pytorch_available
        and raw.cuda_available
        and len(missing_qlora_pkgs) == 0
        and has_gpu_qlora
    )

    training_ready = bool(lora_supported or qlora_supported)

    if not raw.pytorch_available:
        reasons.append("PyTorch is not available in this runtime environment.")
    if not raw.cuda_available:
        reasons.append(
            "CUDA GPU is unavailable (CPU-only environment); local transformer fine-tuning requires an external NVIDIA GPU runtime."
        )
    elif raw.gpu_memory_gb is not None and raw.gpu_memory_gb < min(
        settings.FINETUNING_MIN_VRAM_GB_LORA, settings.FINETUNING_MIN_VRAM_GB_QLORA
    ):
        reasons.append(
            f"Detected GPU VRAM ({raw.gpu_memory_gb:.2f} GB) is below minimum threshold ({settings.FINETUNING_MIN_VRAM_GB_LORA:.1f} GB)."
        )

    if missing_lora_pkgs:
        reasons.append(
            f"Optional fine-tuning packages not installed: {', '.join(missing_lora_pkgs)}."
        )
    if deps.get("bitsandbytes") and not deps["bitsandbytes"].installed:
        reasons.append(
            "4-bit QLoRA quantization package 'bitsandbytes' is not installed (kept optional for CPU environments)."
        )
    elif raw.pytorch_available and not raw.cuda_available and deps["bitsandbytes"].installed:
        reasons.append("4-bit bitsandbytes QLoRA quantization requires CUDA GPU acceleration.")

    # Priority order distinguishes root blockers cleanly
    if training_ready:
        readiness_status = "training_ready"
    elif not raw.pytorch_available or missing_lora_pkgs:
        readiness_status = "dependencies_missing"
    elif not raw.cuda_available:
        readiness_status = "cpu_only_environment"
    elif raw.gpu_memory_gb is not None and raw.gpu_memory_gb < settings.FINETUNING_MIN_VRAM_GB_LORA:
        readiness_status = "insufficient_gpu_memory"
    elif missing_qlora_pkgs:
        readiness_status = "unsupported_quantization"
    else:
        readiness_status = "cuda_unavailable"

    if not reasons:
        reasons.append("Environment meets CUDA GPU, VRAM, and optional dependency requirements.")

    return HardwareCapabilitiesResponse(
        python_version=raw.python_version,
        platform=raw.platform_name,
        cpu_count=raw.cpu_count,
        cpu_available=raw.cpu_count >= 1,
        system_memory_gb=raw.system_memory_gb,
        pytorch_available=raw.pytorch_available,
        pytorch_version=raw.pytorch_version,
        cuda_available=raw.cuda_available,
        gpu_count=raw.gpu_count,
        gpu_name=raw.gpu_name,
        gpu_memory_gb=raw.gpu_memory_gb,
        dependencies=deps,
        lora_supported=lora_supported,
        qlora_supported=qlora_supported,
        training_ready=training_ready,
        allow_cpu_override=settings.FINETUNING_ALLOW_CPU_TRAINING,
        readiness_status=readiness_status,  # type: ignore[arg-type]
        reasons=reasons,
        recommended_environment="Linux/Windows GPU host with NVIDIA CUDA (>= 8 GB VRAM for 3B QLoRA, >= 16 GB VRAM for LoRA / 8B models).",
    )
