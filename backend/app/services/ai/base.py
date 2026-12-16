"""Modular AI provider interfaces, request/result DTOs, and structured provider errors."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

from fastapi import status

from app.core.exceptions import AppException

ProviderName = Literal["groq", "gemini"]


class AIProviderBaseError(AppException):
    """Base exception for Stage 6 AI provider failures."""

    def __init__(
        self,
        detail: str,
        *,
        error_code: str,
        status_code: int,
        provider: str,
        retryable: bool = False,
    ) -> None:
        super().__init__(detail=detail, error_code=error_code, status_code=status_code)
        self.provider = provider
        self.retryable = retryable


class AIProviderConfigError(AIProviderBaseError):
    """Raised when a requested AI provider lacks a configured API key."""

    def __init__(self, provider: str, detail: str | None = None) -> None:
        super().__init__(
            detail=detail or f"AI provider '{provider}' is not configured on the server.",
            error_code="AI_PROVIDER_NOT_CONFIGURED",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            provider=provider,
            retryable=False,
        )


class AIProviderAuthError(AIProviderBaseError):
    """Raised when an upstream provider rejects authentication credentials."""

    def __init__(self, provider: str) -> None:
        super().__init__(
            detail=f"AI provider '{provider}' rejected the configured credentials.",
            error_code="AI_PROVIDER_AUTH_ERROR",
            status_code=status.HTTP_502_BAD_GATEWAY,
            provider=provider,
            retryable=False,
        )


class AIProviderRateLimitError(AIProviderBaseError):
    """Raised when an upstream provider enforces a rate or quota limit."""

    def __init__(self, provider: str, detail: str | None = None) -> None:
        super().__init__(
            detail=detail
            or f"AI provider '{provider}' rate limit reached. Please retry shortly.",
            error_code="AI_RATE_LIMIT_EXCEEDED",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            provider=provider,
            retryable=True,
        )


class AIProviderTimeoutError(AIProviderBaseError):
    """Raised when a provider generation call exceeds the configured timeout."""

    def __init__(self, provider: str) -> None:
        super().__init__(
            detail=f"AI provider '{provider}' timed out before completing generation.",
            error_code="AI_PROVIDER_TIMEOUT",
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            provider=provider,
            retryable=True,
        )


class AIProviderError(AIProviderBaseError):
    """Raised on upstream outages, invalid payloads, or empty provider responses."""

    def __init__(
        self,
        provider: str,
        detail: str,
        *,
        retryable: bool = False,
        error_code: str = "AI_PROVIDER_ERROR",
    ) -> None:
        super().__init__(
            detail=detail,
            error_code=error_code,
            status_code=status.HTTP_502_BAD_GATEWAY,
            provider=provider,
            retryable=retryable,
        )


@dataclass(frozen=True, slots=True)
class ProviderGenerationRequest:
    """Provider-agnostic text generation payload built by PromptBuilder."""

    system_instruction: str
    user_prompt: str
    temperature: float
    max_tokens: int


@dataclass(frozen=True, slots=True)
class ProviderGenerationResult:
    """Standardized response returned by every Stage 6 AIProvider."""

    raw_text: str
    provider: ProviderName
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    latency_ms: int
    finish_reason: str | None = None


class AIProvider(ABC):
    """Abstract interface implemented by GroqProvider, GeminiProvider, and future adapters."""

    provider_name: ProviderName

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Return the configured model identifier for this provider."""

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if non-placeholder credentials are present for this provider."""

    def validate_configuration(self) -> None:
        """Raise AIProviderConfigError if this provider is not ready for requests."""
        if not self.is_configured():
            raise AIProviderConfigError(self.provider_name)

    @abstractmethod
    async def generate(
        self,
        request: ProviderGenerationRequest,
        *,
        timeout_seconds: float,
    ) -> ProviderGenerationResult:
        """Execute a completion call and return standardized ProviderGenerationResult."""
