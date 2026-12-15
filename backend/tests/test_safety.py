"""Security and safety tests for secrets, CORS, headers, bounds, and error masking."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_application


def test_endpoints_and_errors_never_leak_secrets() -> None:
    """Configured secrets and API keys must never appear in any HTTP response."""
    secrets = {
        "SECRET_KEY": "super-secret-jwt-signing-key-value",
        "POSTGRES_PASSWORD": "super-secret-pg-password",
        "DATABASE_URL": "postgresql+asyncpg://user:super-secret-pg-password@localhost:5432/postpilot",
        "GROQ_API_KEY": "gsk_super_secret_groq_token_value",
        "GEMINI_API_KEY": "AIzaSuperSecretGeminiTokenValue",
        "HF_TOKEN": "hf_SuperSecretHuggingFaceToken",
    }
    settings = Settings(_env_file=None, APP_ENV="production", DEBUG=False, **secrets)
    app = create_application(settings=settings)

    @app.get("/_safety/boom")
    async def boom() -> None:
        raise RuntimeError(f"leaked {secrets['GROQ_API_KEY']} and {secrets['SECRET_KEY']}")

    with TestClient(app, raise_server_exceptions=False) as client:
        for method, path in [
            ("GET", "/"),
            ("GET", "/api/v1/health"),
            ("GET", "/api/v1/models/status"),
            ("GET", "/api/v1/openapi.json"),
            ("GET", "/api/v1/nonexistent"),
            ("GET", "/_safety/boom"),
        ]:
            resp = client.request(method, path)
            body = resp.text
            for secret_val in secrets.values():
                assert secret_val not in body, f"Secret leaked in {method} {path}"
                assert "super-secret-pg-password" not in body


def test_cors_blocks_untrusted_origins_and_disables_dev_fallback_in_prod() -> None:
    """Production CORS only trusts explicit configured origins and rejects evil origins."""
    settings = Settings(
        _env_file=None,
        APP_ENV="production",
        SECRET_KEY="prod-cors-test-secret-key-at-least-32-chars",
        FRONTEND_URL="https://app.postpilot.ai",
        CORS_ORIGINS="",
    )
    assert settings.cors_origins_list == ["https://app.postpilot.ai"]

    app = create_application(settings=settings)
    with TestClient(app) as client:
        evil_preflight = client.options(
            "/api/v1/health",
            headers={
                "Origin": "https://evil.attacker.example",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert "access-control-allow-origin" not in evil_preflight.headers

        evil_get = client.get(
            "/api/v1/health",
            headers={"Origin": "https://evil.attacker.example"},
        )
        assert "access-control-allow-origin" not in evil_get.headers

        allowed_get = client.get(
            "/api/v1/health",
            headers={"Origin": "https://app.postpilot.ai"},
        )
        assert allowed_get.headers.get("access-control-allow-origin") == "https://app.postpilot.ai"


def test_request_id_sanitization_prevents_log_and_header_injection(client: TestClient) -> None:
    """Unsafe or oversized X-Request-ID headers are replaced with a fresh UUID4."""
    malicious_ids = [
        "bad id with spaces",
        "bad;injection=1",
        "a" * 65,
        "req/../../etc/passwd",
    ]
    for bad_id in malicious_ids:
        resp = client.get("/api/v1/health", headers={"X-Request-ID": bad_id})
        assert resp.status_code == 200
        returned_id = resp.headers["X-Request-ID"]
        assert returned_id != bad_id
        parsed = uuid.UUID(returned_id, version=4)
        assert str(parsed) == returned_id


def test_settings_rejects_out_of_bounds_values() -> None:
    """Settings enforces strict validation bounds on ports, top_k, temperature, and env."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, POSTGRES_PORT=70000)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, RETRIEVAL_TOP_K=0)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, LOCAL_TEMPERATURE=3.5)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, APP_ENV="invalid_env")


def test_database_logs_never_expose_password(caplog: pytest.LogCaptureFixture) -> None:
    """Database engine initialization and failed health checks never log DB passwords."""
    import asyncio
    import logging

    from app.db.session import DatabaseManager

    secret_pw = "SuperSensitivePgPass987!"
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        POSTGRES_HOST="127.0.0.1",
        POSTGRES_PORT=59999,
        POSTGRES_USER="postpilot_user",
        POSTGRES_PASSWORD=secret_pw,
        DB_HEALTH_TIMEOUT=0.2,
    )
    manager = DatabaseManager()
    with caplog.at_level(logging.INFO):
        manager.initialize(settings)
        status = asyncio.run(manager.check_health())
        asyncio.run(manager.dispose())

    assert status == "disconnected"
    combined_logs = "\n".join(record.getMessage() for record in caplog.records)
    assert secret_pw not in combined_logs
    assert "postpilot_user:***@127.0.0.1:59999" in combined_logs
