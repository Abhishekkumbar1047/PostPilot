"""Application configuration powered by Pydantic v2 settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = Path(__file__).resolve().parents[2]

_PLACEHOLDER_SECRETS = {
    "",
    "change-me-to-a-secure-random-string",
    "change-me-db-password",
    "your_groq_api_key_here",
    "your_gemini_api_key_here",
    "your_huggingface_token_if_required",
}


def _is_configured_secret(value: str) -> bool:
    """Return True when a secret/key value is non-empty and not a template placeholder."""
    cleaned = value.strip()
    if cleaned in _PLACEHOLDER_SECRETS:
        return False
    return not cleaned.lower().startswith("your_")


class Settings(BaseSettings):
    """Central typed settings loaded from environment variables and root `.env`."""

    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BACKEND_ROOT / ".env")),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # --- Application ---
    APP_NAME: str = "PostPilot AI"
    APP_VERSION: str = "0.1.0"
    APP_ENV: Literal["development", "staging", "production", "test"] = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    SECRET_KEY: str = "change-me-to-a-secure-random-string"

    # --- CORS & Frontend ---
    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ORIGINS: str | list[str] = ""

    # --- PostgreSQL Database ---
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = Field(default=5432, ge=1, le=65535)
    POSTGRES_DB: str = "postpilot"
    POSTGRES_USER: str = "postpilot_user"
    POSTGRES_PASSWORD: str = "change-me-db-password"
    DATABASE_URL: str = (
        "postgresql+asyncpg://postpilot_user:change-me-db-password@localhost:5432/postpilot"
    )
    DATABASE_URL_SYNC: str = (
        "postgresql+psycopg2://postpilot_user:change-me-db-password@localhost:5432/postpilot"
    )

    # --- External LLM APIs ---
    GROQ_API_KEY: str = ""
    GROQ_DEFAULT_MODEL: str = "llama-3.1-8b-instant"
    GEMINI_API_KEY: str = ""
    GEMINI_DEFAULT_MODEL: str = "gemini-2.0-flash"

    # --- Embeddings & FAISS Retrieval ---
    EMBEDDING_MODEL_NAME: str = "sentence-transformers/all-MiniLM-L6-v2"
    FAISS_INDEX_PATH: str = "./ml/artifacts/faiss_index/posts.index"
    FAISS_METADATA_PATH: str = "./ml/artifacts/faiss_index/metadata.json"
    RETRIEVAL_TOP_K: int = Field(default=3, ge=1, le=20)

    # --- Local Fine-Tuned Model (PEFT / LoRA / QLoRA) ---
    BASE_MODEL_NAME: str = "meta-llama/Llama-3.2-3B-Instruct"
    LORA_ADAPTER_PATH: str = "./ml/artifacts/adapters/postpilot-lora-v1"
    HF_TOKEN: str = ""
    USE_4BIT_QUANTIZATION: bool = True
    LOCAL_MAX_NEW_TOKENS: int = Field(default=450, ge=32, le=4096)
    LOCAL_TEMPERATURE: float = Field(default=0.7, ge=0.0, le=2.0)

    # --- Evaluation & Logging ---
    EVAL_RESULTS_DIR: str = "./ml/evaluation/results"
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = False

    @property
    def cors_origins_list(self) -> list[str]:
        """Return deduplicated allowed CORS origins including `FRONTEND_URL`."""
        origins: list[str] = []
        if isinstance(self.CORS_ORIGINS, str):
            raw_items = [item.strip() for item in self.CORS_ORIGINS.split(",") if item.strip()]
        else:
            raw_items = [str(item).strip() for item in self.CORS_ORIGINS if str(item).strip()]

        candidates = [self.FRONTEND_URL.strip(), *raw_items]
        if self.APP_ENV == "development":
            candidates.extend(["http://localhost:5173", "http://127.0.0.1:5173"])

        for origin in candidates:
            if origin and origin not in origins:
                origins.append(origin)
        return origins

    @property
    def is_groq_configured(self) -> bool:
        """Return True if a non-placeholder Groq API key is configured."""
        return _is_configured_secret(self.GROQ_API_KEY)

    @property
    def is_gemini_configured(self) -> bool:
        """Return True if a non-placeholder Gemini API key is configured."""
        return _is_configured_secret(self.GEMINI_API_KEY)

    @property
    def is_hf_configured(self) -> bool:
        """Return True if a non-placeholder Hugging Face token is configured."""
        return _is_configured_secret(self.HF_TOKEN)

    def resolve_project_path(self, path_value: str) -> Path:
        """Resolve a configured relative path against the repository root."""
        candidate = Path(path_value)
        if candidate.is_absolute():
            return candidate
        return (PROJECT_ROOT / candidate).resolve()


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
