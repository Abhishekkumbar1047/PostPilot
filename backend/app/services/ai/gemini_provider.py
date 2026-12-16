"""Google Gemini provider implementation using the official `google-genai` SDK."""

from __future__ import annotations

import asyncio
import time
from typing import Any, Callable

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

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


class GeminiProvider(AIProvider):
    """Alternative AI content generation provider powered by Google Gemini."""

    provider_name: ProviderName = "gemini"

    def __init__(
        self,
        settings: Settings,
        *,
        client_factory: Callable[[str], Any] | None = None,
    ) -> None:
        self.settings = settings
        self._client_factory = client_factory

    @property
    def model_name(self) -> str:
        return self.settings.effective_gemini_model

    def is_configured(self) -> bool:
        return self.settings.is_gemini_configured

    def _build_client(self) -> Any:
        if self._client_factory is not None:
            return self._client_factory(self.settings.GEMINI_API_KEY)
        return genai.Client(api_key=self.settings.GEMINI_API_KEY)

    async def generate(
        self,
        request: ProviderGenerationRequest,
        *,
        timeout_seconds: float,
    ) -> ProviderGenerationResult:
        self.validate_configuration()
        started = time.perf_counter()
        client = self._build_client()

        config = types.GenerateContentConfig(
            system_instruction=request.system_instruction,
            temperature=request.temperature,
            max_output_tokens=request.max_tokens,
        )

        try:
            response = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=self.model_name,
                    contents=request.user_prompt,
                    config=config,
                ),
                timeout=timeout_seconds,
            )
        except (asyncio.TimeoutError, TimeoutError) as exc:
            raise AIProviderTimeoutError(self.provider_name) from exc
        except genai_errors.APIError as exc:
            code = getattr(exc, "code", None)
            if code in {401, 403}:
                raise AIProviderAuthError(self.provider_name) from exc
            if code == 429:
                raise AIProviderRateLimitError(self.provider_name) from exc
            if code in {408, 504}:
                raise AIProviderTimeoutError(self.provider_name) from exc
            if isinstance(code, int) and code >= 500:
                raise AIProviderError(
                    self.provider_name,
                    "Gemini API is temporarily unavailable.",
                    retryable=True,
                ) from exc
            raise AIProviderError(
                self.provider_name,
                "Gemini request could not be completed.",
                retryable=False,
            ) from exc
        except Exception as exc:  # noqa: BLE001 - normalize transport/SDK failures safely
            raise AIProviderError(
                self.provider_name,
                "Unexpected error communicating with Gemini API.",
                retryable=False,
            ) from exc

        text = getattr(response, "text", None)
        if not isinstance(text, str) or not text.strip():
            raise AIProviderError(
                self.provider_name,
                "Gemini returned an empty generation response.",
                retryable=False,
            )

        usage = getattr(response, "usage_metadata", None)
        prompt_tokens = (
            getattr(usage, "prompt_token_count", None) if usage is not None else None
        )
        completion_tokens = (
            getattr(usage, "candidates_token_count", None) if usage is not None else None
        )
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))

        return ProviderGenerationResult(
            raw_text=text.strip(),
            provider=self.provider_name,
            model=self.model_name,
            prompt_tokens=prompt_tokens if isinstance(prompt_tokens, int) else None,
            completion_tokens=completion_tokens if isinstance(completion_tokens, int) else None,
            latency_ms=latency_ms,
        )
