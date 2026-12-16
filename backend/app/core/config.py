"""Application configuration powered by Pydantic v2 settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url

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
    JWT_ALGORITHM: Literal["HS256"] = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, ge=1, le=1440)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1, le=90)
    JWT_ISSUER: str = "postpilot-api"
    AUTH_RATE_LIMIT_ENABLED: bool = True
    AUTH_REGISTER_MAX_ATTEMPTS_PER_MINUTE: int = Field(default=10, ge=1, le=500)
    AUTH_LOGIN_MAX_ATTEMPTS_PER_MINUTE: int = Field(default=10, ge=1, le=500)
    AUTH_REFRESH_MAX_ATTEMPTS_PER_MINUTE: int = Field(default=30, ge=1, le=1000)
    AUTH_TRUST_PROXY_HEADERS: bool = False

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
    DB_POOL_SIZE: int = Field(default=5, ge=1, le=100)
    DB_MAX_OVERFLOW: int = Field(default=10, ge=0, le=100)
    DB_POOL_TIMEOUT: int = Field(default=30, ge=1, le=300)
    DB_POOL_RECYCLE: int = Field(default=1800, ge=60, le=86400)
    DB_CONNECT_TIMEOUT: int = Field(default=5, ge=1, le=60)
    DB_HEALTH_TIMEOUT: float = Field(default=0.5, gt=0.05, le=10.0)
    DB_SSL_MODE: Literal["disable", "prefer", "require"] = "prefer"
    DB_ECHO: bool = False

    # --- External LLM APIs (Stage 6 Generation & Retrieval Stages) ---
    GROQ_API_KEY: str = ""
    GROQ_DEFAULT_MODEL: str = "llama-3.1-8b-instant"
    GROQ_MODEL: str = ""
    GEMINI_API_KEY: str = ""
    GEMINI_DEFAULT_MODEL: str = "gemini-2.0-flash"
    GEMINI_MODEL: str = ""
    AI_DEFAULT_PROVIDER: Literal["groq", "gemini"] = "groq"
    AI_FALLBACK_ENABLED: bool = False
    AI_REQUEST_TIMEOUT_SECONDS: float = Field(default=30.0, gt=1.0, le=180.0)
    AI_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    AI_TEMPERATURE: float = Field(default=0.7, ge=0.0, le=2.0)
    AI_SHORT_MAX_TOKENS: int = Field(default=350, ge=64, le=2048)
    AI_MEDIUM_MAX_TOKENS: int = Field(default=650, ge=128, le=4096)
    AI_LONG_MAX_TOKENS: int = Field(default=1000, ge=256, le=4096)
    AI_GENERATION_MAX_CALLS_PER_MINUTE: int = Field(default=20, ge=1, le=600)

    # --- Embeddings & FAISS Retrieval ---
    EMBEDDING_MODEL_NAME: str = "sentence-transformers/all-MiniLM-L6-v2"
    FAISS_INDEX_PATH: str = "./ml/artifacts/faiss_index/posts.index"
    FAISS_METADATA_PATH: str = "./ml/artifacts/faiss_index/metadata.json"
    RETRIEVAL_TOP_K: int = Field(default=3, ge=1, le=20)
    RAG_INDEX_STORAGE_DIR: str = "./backend/storage/rag_indexes"
    RAG_EMBEDDING_DIMENSION: int = Field(default=384, ge=32, le=4096)
    RAG_SIMILARITY_THRESHOLD: float = Field(default=0.25, ge=-1.0, le=1.0)
    RAG_MAX_EXEMPLARS: int = Field(default=3, ge=1, le=10)
    RAG_MAX_CONTEXT_CHARS: int = Field(default=3200, ge=400, le=12000)
    RAG_INDEX_BATCH_SIZE: int = Field(default=64, ge=1, le=512)
    RAG_PRELOAD_EMBEDDER: bool = False

    # --- Local Fine-Tuned Model (PEFT / LoRA / QLoRA) ---
    BASE_MODEL_NAME: str = "meta-llama/Llama-3.2-3B-Instruct"
    LORA_ADAPTER_PATH: str = "./ml/artifacts/adapters/postpilot-lora-v1"
    HF_TOKEN: str = ""
    USE_4BIT_QUANTIZATION: bool = True
    LOCAL_MAX_NEW_TOKENS: int = Field(default=450, ge=32, le=4096)
    LOCAL_TEMPERATURE: float = Field(default=0.7, ge=0.0, le=2.0)
    FINETUNING_STORAGE_DIR: str = "./backend/storage/finetuning"
    FINETUNING_ADAPTER_STORAGE_DIR: str = "./backend/storage/adapters"
    FINETUNING_ALLOW_CPU_TRAINING: bool = False
    FINETUNING_MIN_VRAM_GB_LORA: float = Field(default=6.0, gt=0.0, le=128.0)
    FINETUNING_MIN_VRAM_GB_QLORA: float = Field(default=6.0, gt=0.0, le=128.0)
    FINETUNING_MAX_TRAINING_EXAMPLES: int = Field(default=10000, ge=10, le=200000)
    FINETUNING_DEFAULT_VAL_RATIO: float = Field(default=0.15, gt=0.0, lt=0.5)

    # --- Evaluation & Logging ---
    EVAL_RESULTS_DIR: str = "./ml/evaluation/results"
    EVAL_MAX_EXAMPLES_PER_RUN: int = Field(default=50, ge=1, le=500)
    EVAL_MAX_DATASET_EXAMPLES: int = Field(default=2000, ge=10, le=50000)
    EVAL_BERTSCORE_MODEL: str = "roberta-large"
    EVAL_ALLOW_AUTO_MODEL_DOWNLOAD: bool = False
    EVAL_ENABLE_COST_ESTIMATION: bool = False
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = False

    # --- Dataset Processing (Stage 7) ---
    DATASET_MAX_UPLOAD_BYTES: int = Field(default=10 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024)
    DATASET_MAX_RECORDS: int = Field(default=5000, ge=10, le=100_000)
    DATASET_BATCH_SIZE: int = Field(default=100, ge=1, le=2000)
    DATASET_STORAGE_DIR: str = "./backend/storage/datasets"
    DATASET_DUPLICATE_STRATEGY: Literal["keep_first", "error"] = "keep_first"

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
    def effective_groq_model(self) -> str:
        """Return explicit GROQ_MODEL override or fall back to GROQ_DEFAULT_MODEL."""
        return self.GROQ_MODEL.strip() or self.GROQ_DEFAULT_MODEL

    @property
    def effective_gemini_model(self) -> str:
        """Return explicit GEMINI_MODEL override or fall back to GEMINI_DEFAULT_MODEL."""
        return self.GEMINI_MODEL.strip() or self.GEMINI_DEFAULT_MODEL

    @property
    def is_hf_configured(self) -> bool:
        """Return True if a non-placeholder Hugging Face token is configured."""
        return _is_configured_secret(self.HF_TOKEN)

    @property
    def is_secret_key_configured(self) -> bool:
        """Return True if SECRET_KEY is strong, non-placeholder, and >= 32 chars."""
        cleaned = self.SECRET_KEY.strip()
        return (
            _is_configured_secret(cleaned)
            and len(cleaned) >= 32
            and len(set(cleaned)) >= 8
        )

    def validate_runtime_security(self) -> None:
        """Fail fast if production or staging runs without a strong SECRET_KEY."""
        if self.APP_ENV in {"production", "staging"} and not self.is_secret_key_configured:
            raise RuntimeError(
                f"{self.APP_ENV.capitalize()} SECRET_KEY must be configured with at least "
                "32 non-placeholder characters and sufficient entropy."
            )

    def build_postgres_url(self, *, async_driver: bool = True) -> str:
        """Construct a PostgreSQL SQLAlchemy URL safely from component settings."""
        drivername = "postgresql+asyncpg" if async_driver else "postgresql+psycopg2"
        url = URL.create(
            drivername=drivername,
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_HOST,
            port=self.POSTGRES_PORT,
            database=self.POSTGRES_DB,
        )
        return url.render_as_string(hide_password=False)

    @property
    def effective_database_url(self) -> str:
        """Return explicit DATABASE_URL if set, otherwise build async URL from POSTGRES_*."""
        if "DATABASE_URL" in self.model_fields_set and self.DATABASE_URL.strip():
            return self.DATABASE_URL.strip()
        postgres_fields = {
            "POSTGRES_HOST",
            "POSTGRES_PORT",
            "POSTGRES_DB",
            "POSTGRES_USER",
            "POSTGRES_PASSWORD",
        }
        if postgres_fields & self.model_fields_set:
            return self.build_postgres_url(async_driver=True)
        return self.DATABASE_URL.strip() or self.build_postgres_url(async_driver=True)

    @property
    def effective_database_url_sync(self) -> str:
        """Return explicit DATABASE_URL_SYNC if set, otherwise build sync URL for Alembic."""
        if "DATABASE_URL_SYNC" in self.model_fields_set and self.DATABASE_URL_SYNC.strip():
            return self.DATABASE_URL_SYNC.strip()
        postgres_fields = {
            "POSTGRES_HOST",
            "POSTGRES_PORT",
            "POSTGRES_DB",
            "POSTGRES_USER",
            "POSTGRES_PASSWORD",
        }
        if postgres_fields & self.model_fields_set:
            return self.build_postgres_url(async_driver=False)
        return self.DATABASE_URL_SYNC.strip() or self.build_postgres_url(async_driver=False)

    @property
    def masked_database_url(self) -> str:
        """Return database URL with password redacted for safe diagnostics."""
        try:
            return make_url(self.effective_database_url).render_as_string(hide_password=True)
        except Exception:
            return "<unparseable-database-url>"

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
