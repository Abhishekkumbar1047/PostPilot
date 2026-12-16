"""Factory returning configured AIProvider instances for Stage 6 generation."""

from __future__ import annotations

from app.core.config import Settings
from app.core.exceptions import BadRequestError
from app.services.ai.base import AIProvider, ProviderName
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.groq_provider import GroqProvider


class AIProviderFactory:
    """Resolves supported AI provider adapters by validated name."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def get_provider(self, name: ProviderName | str) -> AIProvider:
        """Instantiate an AIProvider matching the validated provider key."""
        normalized = name.strip().lower()
        if normalized == "groq":
            return GroqProvider(self.settings)
        if normalized == "gemini":
            return GeminiProvider(self.settings)
        raise BadRequestError(
            f"Unsupported AI provider '{name}'. Supported providers: groq, gemini.",
            error_code="UNSUPPORTED_AI_PROVIDER",
        )

    def get_alternative_provider(self, primary: ProviderName) -> AIProvider:
        """Return the secondary configured provider for controlled fallback."""
        alt: ProviderName = "gemini" if primary == "groq" else "groq"
        return self.get_provider(alt)
