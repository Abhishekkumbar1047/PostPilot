"""Shared Stage 10 evaluation types, tokenizers, and capability descriptors."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

MetricStatus = Literal["computed", "unavailable"]

SUPPORTED_GENERATION_METHODS: tuple[str, ...] = (
    "standard_llm",
    "rag_few_shot",
    "local_lora",
)

SUPPORTED_METRICS: tuple[str, ...] = (
    "bleu",
    "rouge",
    "bert_score",
    "semantic_similarity",
    "relevance",
    "readability",
    "diversity",
    "performance",
)

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?|#?[A-Za-z0-9_]+")
_SENTENCE_SPLIT_RE = re.compile(r"[.!?]+(?:\s+|$)|\n+")


def tokenize_words(text: str) -> list[str]:
    """Extract normalized lowercase alphanumeric/hashtag tokens for deterministic metrics."""
    if not text or not text.strip():
        return []
    return [tok.lower() for tok in _TOKEN_RE.findall(text)]


def split_sentences(text: str) -> list[str]:
    """Split text cleanly into non-empty sentence/line segments."""
    if not text or not text.strip():
        return []
    parts = [part.strip() for part in _SENTENCE_SPLIT_RE.split(text) if part and part.strip()]
    return parts or [text.strip()]


@dataclass(slots=True)
class MetricResult:
    """Standardized self-describing output produced by each metric evaluator."""

    name: str
    status: MetricStatus
    score: float | None = None
    subscores: dict[str, float | None] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)
    reason: str | None = None
    method_label: str = ""
    limitation: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "score": self.score,
            "subscores": self.subscores,
            "details": self.details,
            "reason": self.reason,
            "method_label": self.method_label,
            "limitation": self.limitation,
        }
