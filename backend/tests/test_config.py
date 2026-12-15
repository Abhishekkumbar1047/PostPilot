"""Unit tests for application configuration (`app.core.config`)."""

from __future__ import annotations

from pathlib import Path

from app.core.config import PROJECT_ROOT, Settings


def test_default_settings_values() -> None:
    """Settings expose expected defaults matching `.env.example`."""
    settings = Settings(_env_file=None)
    assert settings.APP_NAME == "PostPilot AI"
    assert settings.API_V1_PREFIX == "/api/v1"
    assert settings.BASE_MODEL_NAME == "meta-llama/Llama-3.2-3B-Instruct"
    assert settings.RETRIEVAL_TOP_K == 3


def test_placeholder_keys_treated_as_unconfigured() -> None:
    """Template placeholder keys must report as unconfigured."""
    settings = Settings(
        _env_file=None,
        GROQ_API_KEY="your_groq_api_key_here",
        GEMINI_API_KEY="your_gemini_api_key_here",
        HF_TOKEN="your_huggingface_token_if_required",
    )
    assert settings.is_groq_configured is False
    assert settings.is_gemini_configured is False
    assert settings.is_hf_configured is False


def test_real_keys_detected_as_configured() -> None:
    """Non-placeholder API keys report as configured."""
    settings = Settings(
        _env_file=None,
        GROQ_API_KEY="gsk_example_configured_value",
        GEMINI_API_KEY="AIzaExampleConfiguredValue",
        HF_TOKEN="hf_exampleConfiguredValue",
    )
    assert settings.is_groq_configured is True
    assert settings.is_gemini_configured is True
    assert settings.is_hf_configured is True


def test_cors_origins_parsing_and_deduplication() -> None:
    """Comma-separated CORS origins combine cleanly with FRONTEND_URL."""
    settings = Settings(
        _env_file=None,
        APP_ENV="development",
        FRONTEND_URL="http://localhost:5173",
        CORS_ORIGINS="http://localhost:3000, http://localhost:5173, https://postpilot.example",
    )
    origins = settings.cors_origins_list
    assert origins == [
        "http://localhost:5173",
        "http://localhost:3000",
        "https://postpilot.example",
        "http://127.0.0.1:5173",
    ]


def test_resolve_project_path() -> None:
    """Relative paths resolve from PROJECT_ROOT while absolute paths stay unchanged."""
    settings = Settings(_env_file=None)
    resolved = settings.resolve_project_path("./ml/artifacts/faiss_index/posts.index")
    assert resolved == (PROJECT_ROOT / "ml/artifacts/faiss_index/posts.index").resolve()

    abs_path = Path("/tmp/custom.index").resolve()
    assert settings.resolve_project_path(str(abs_path)) == abs_path
