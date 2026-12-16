"""Groq Cloud API provider implementation using the official `groq` Python SDK."""

from __future__ import annotations

import asyncio
import time
from typing import Any, Callable

import groq
from groq import AsyncGroq

from app.core.config import Settings
from app.services.ai.base import (
    AIProvider,
    AIProviderAuthError,
    AIProviderError,
    AIProviderRateLimitError,
    AIProviderTimeoutError,
    ProviderGenerationRequest,
    ProviderGenerationResult,
    ProviderName,
)


class GroqProvider(AIProvider):
    """Primary AI content generation provider powered by Groq Chat Completions."""

    provider_name: ProviderName = "groq"

    def __init__(
        self,
        settings: Settings,
        *,
        client_factory: Callable[[str, float], Any] | None = None,
    ) -> None:
        self.settings = settings
        self._client_factory = client_factory

    @property
    def model_name(self) -> str:
        return self.settings.effective_groq_model

    def is_configured(self) -> bool:
        return self.settings.is_groq_configured

    def _build_client(self, timeout_seconds: float) -> Any:
        if self._client_factory is not None:
            return self._client_factory(self.settings.GROQ_API_KEY, timeout_seconds)
        return AsyncGroq(
            api_key=self.settings.GROQ_API_KEY,
            timeout=timeout_seconds,
            max_retries=0,
        )

    async def generate(
        self,
        request: ProviderGenerationRequest,
        *,
        timeout_seconds: float,
    ) -> ProviderGenerationResult:
        self.validate_configuration()
        started = time.perf_counter()
        client = self._build_client(timeout_seconds)

        try:
            response = await asyncio.wait_for(
                client.chat.completions.create(
                    model=self.model_name,
                    messages=[
                        {"role": "system", "content": request.system_instruction},
                        {"role": "user", "content": request.user_prompt},
                    ],
                    temperature=request.temperature,
                    max_completion_tokens=request.max_tokens,
                ),
                timeout=timeout_seconds,
            )
        except (groq.AuthenticationError, groq.PermissionDeniedError) as exc:
            raise AIProviderAuthError(self.provider_name) from exc
        except groq.RateLimitError as exc:
            raise AIProviderRateLimitError(self.provider_name) from exc
        except (groq.APITimeoutError, asyncio.TimeoutError, TimeoutError) as exc:
            raise AIProviderTimeoutError(self.provider_name) from exc
        except (groq.APIConnectionError, groq.InternalServerError) as exc:
            raise AIProviderError(
                self.provider_name,
                "Groq API is temporarily unavailable.",
                retryable=True,
            ) from exc
        except groq.APIStatusError as exc:
            status_code = getattr(exc, "status_code", None)
            retryable = status_code in {408, 409, 429, 500, 502, 503, 504}
            raise AIProviderError(
                self.provider_name,
                "Groq request could not be completed.",
                retryable=retryable,
            ) from exc
        except groq.GroqError as exc:
            raise AIProviderError(
                self.provider_name,
                "Unexpected Groq SDK communication error.",
                retryable=False,
            ) from exc

        choices = getattr(response, "choices", None)
        if not choices or not isinstance(choices, list):
            raise AIProviderError(
                self.provider_name,
                "Groq returned a malformed response without completion choices.",
                retryable=False,
            )

        first_choice = choices[0]
        message = getattr(first_choice, "message", None)
        content = getattr(message, "content", None)
        if not isinstance(content, str) or not content.strip():
            raise AIProviderError(
                self.provider_name,
                "Groq returned an empty generation response.",
                retryable=False,
            )

        usage = getattr(response, "usage", None)
        prompt_tokens = getattr(usage, "prompt_tokens", None) if usage is not None else None
        completion_tokens = (
            getattr(usage, "completion_tokens", None) if usage is not None else None
        )
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))

        return ProviderGenerationResult(
            raw_text=content.strip(),
            provider=self.provider_name,
            model=getattr(response, "model", None) or self.model_name,
            prompt_tokens=prompt_tokens if isinstance(prompt_tokens, int) else None,
            completion_tokens=completion_tokens if isinstance(completion_tokens, int) else None,
            latency_ms=latency_ms,
            finish_reason=getattr(first_choice, "finish_reason", None),
        )
