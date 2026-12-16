"""Stage 12 tests for auth rate limiting, security headers, SSL config, liveness/readiness & hygiene."""

from __future__ import annotations

import asyncio
import time
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import PROJECT_ROOT, Settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.base import Base
from app.db.session import build_async_engine
from app.main import create_application


def _ensure_tables(client: TestClient) -> None:
    async def _create() -> None:
        async with client.app.state.db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_create())


def test_auth_rate_limiting_uniform_429_and_proxy_header_protection(tmp_path: Path) -> None:
    db_file = tmp_path / f"stage12_rl_{uuid.uuid4().hex[:8]}.db"
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        SECRET_KEY="stage12-test-jwt-secret-key-at-least-32-chars",
        DATABASE_URL=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        AUTH_RATE_LIMIT_ENABLED=True,
        AUTH_REGISTER_MAX_ATTEMPTS_PER_MINUTE=2,
        AUTH_LOGIN_MAX_ATTEMPTS_PER_MINUTE=2,
        AUTH_REFRESH_MAX_ATTEMPTS_PER_MINUTE=2,
        AUTH_TRUST_PROXY_HEADERS=False,
    )
    app = create_application(settings=settings)
    with TestClient(app) as client:
        _ensure_tables(client)

        # Register 2 users succeeds; 3rd triggers 429 even with spoofed X-Forwarded-For
        for idx in range(2):
            resp = client.post(
                "/api/v1/auth/register",
                json={
                    "email": f"u{idx}@postpilot.ai",
                    "full_name": f"User {idx}",
                    "password": "StrongPassword123",
                },
            )
            assert resp.status_code == 201
            tokens = resp.json()["tokens"]

        reg_blocked = client.post(
            "/api/v1/auth/register",
            headers={"X-Forwarded-For": "203.0.113.99"},
            json={
                "email": "u2@postpilot.ai",
                "full_name": "User 2",
                "password": "StrongPassword123",
            },
        )
        assert reg_blocked.status_code == 429
        assert reg_blocked.json()["error_code"] == "RATE_LIMIT_EXCEEDED"
        assert int(reg_blocked.headers["Retry-After"]) >= 1

        # Login rate limit treats unknown and real emails uniformly without account enumeration
        login_1 = client.post(
            "/api/v1/auth/login",
            json={"email": "u0@postpilot.ai", "password": "WrongPassword1"},
        )
        assert login_1.status_code == 401
        login_2 = client.post(
            "/api/v1/auth/login",
            json={"email": "nonexistent@postpilot.ai", "password": "WrongPassword1"},
        )
        assert login_2.status_code == 401

        login_blocked = client.post(
            "/api/v1/auth/login",
            headers={"X-Forwarded-For": "198.51.100.42"},
            json={"email": "nonexistent@postpilot.ai", "password": "StrongPassword123"},
        )
        assert login_blocked.status_code == 429
        assert login_blocked.json()["error_code"] == "RATE_LIMIT_EXCEEDED"

        # Refresh rate limit enforced uniformly
        r1 = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
        assert r1.status_code == 200
        r2 = client.post(
            "/api/v1/auth/refresh", json={"refresh_token": r1.json()["refresh_token"]}
        )
        assert r2.status_code == 200
        r3 = client.post(
            "/api/v1/auth/refresh", json={"refresh_token": r2.json()["refresh_token"]}
        )
        assert r3.status_code == 429


def test_sliding_window_limiter_recovery_and_trusted_proxy_isolation(tmp_path: Path) -> None:
    limiter = SlidingWindowRateLimiter(window_seconds=0.05)
    limiter.check_and_record(scope="login", client_key="1.2.3.4", max_attempts=1)
    # Wait past window so user is never permanently locked out
    time.sleep(0.06)
    limiter.check_and_record(scope="login", client_key="1.2.3.4", max_attempts=1)

    db_file = tmp_path / f"stage12_proxy_{uuid.uuid4().hex[:8]}.db"
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        SECRET_KEY="stage12-test-jwt-secret-key-at-least-32-chars",
        DATABASE_URL=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        AUTH_LOGIN_MAX_ATTEMPTS_PER_MINUTE=1,
        AUTH_TRUST_PROXY_HEADERS=True,
    )
    app = create_application(settings=settings)
    with TestClient(app) as client:
        _ensure_tables(client)
        # Two different valid forwarded client IPs are bucketed independently
        resp_a = client.post(
            "/api/v1/auth/login",
            headers={"X-Forwarded-For": "198.51.100.1"},
            json={"email": "nobody@postpilot.ai", "password": "Password123"},
        )
        assert resp_a.status_code == 401
        resp_b = client.post(
            "/api/v1/auth/login",
            headers={"X-Forwarded-For": "198.51.100.2"},
            json={"email": "nobody@postpilot.ai", "password": "Password123"},
        )
        assert resp_b.status_code == 401
        resp_a2 = client.post(
            "/api/v1/auth/login",
            headers={"X-Forwarded-For": "198.51.100.1"},
            json={"email": "nobody@postpilot.ai", "password": "Password123"},
        )
        assert resp_a2.status_code == 429


def test_security_headers_liveness_readiness_and_pg_ssl_options(tmp_path: Path) -> None:
    # Development omits HSTS while setting baseline security headers
    dev_settings = Settings(
        _env_file=None,
        APP_ENV="development",
        SECRET_KEY="dev-secret-not-for-prod-at-least-32-chars",
    )
    dev_app = create_application(settings=dev_settings)
    with TestClient(dev_app) as dev_client:
        live = dev_client.get("/api/v1/health/live")
        assert live.status_code == 200
        assert live.json()["status"] == "alive"
        assert live.headers["X-Content-Type-Options"] == "nosniff"
        assert live.headers["X-Frame-Options"] == "DENY"
        assert "Strict-Transport-Security" not in live.headers

    # Production adds HSTS and ready/not_ready probes cleanly
    db_file = tmp_path / f"stage12_prod_{uuid.uuid4().hex[:8]}.db"
    prod_settings = Settings(
        _env_file=None,
        APP_ENV="production",
        DEBUG=False,
        SECRET_KEY="prod-strong-random-key-with-unique-chars-987654",
        DATABASE_URL=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        FRONTEND_URL="https://app.postpilot.example",
    )
    prod_app = create_application(settings=prod_settings)
    with TestClient(prod_app) as prod_client:
        ready = prod_client.get("/api/v1/health/ready")
        assert ready.status_code == 200
        assert ready.json()["status"] == "ready"
        assert ready.json()["database"] == "connected"
        assert "Strict-Transport-Security" in ready.headers
        assert "sqlite" not in ready.text.lower()

    # Disconnected readiness probe returns HTTP 503
    uninit_app = create_application(settings=dev_settings)
    with TestClient(uninit_app) as uninit_client:
        uninit_client.app.state.db.engine = None
        uninit_client.app.state.db.session_factory = None
        not_ready = uninit_client.get("/api/v1/health/ready")
        assert not_ready.status_code == 503
        assert not_ready.json()["status"] == "not_ready"

    # PostgreSQL SSL mode propagation to create_async_engine (without live DB)
    pg_ssl_settings = Settings(
        _env_file=None,
        APP_ENV="production",
        SECRET_KEY="prod-strong-random-key-with-unique-chars-987654",
        DATABASE_URL="postgresql+asyncpg://user:pass@pg.example:5432/postpilot",
        DB_SSL_MODE="require",
    )
    with patch("app.db.session.create_async_engine") as mock_create:
        build_async_engine(pg_ssl_settings)
        kwargs = mock_create.call_args.kwargs
        assert kwargs["connect_args"]["ssl"] == "require"
        assert kwargs["pool_pre_ping"] is True


def test_env_example_and_frontend_bundle_secret_hygiene() -> None:
    env_example = (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")
    assert "SECRET_KEY=change-me-to-a-secure-random-string" in env_example
    assert "GROQ_API_KEY=your_groq_api_key_here" in env_example
    assert "GEMINI_API_KEY=your_gemini_api_key_here" in env_example

    frontend_src = PROJECT_ROOT / "frontend" / "src"
    for ts_file in frontend_src.rglob("*.ts*"):
        text = ts_file.read_text(encoding="utf-8")
        for forbidden in ("VITE_GROQ_API_KEY", "VITE_GEMINI_API_KEY", "VITE_SECRET_KEY", "POSTGRES_PASSWORD"):
            assert forbidden not in text, f"Forbidden server secret reference in {ts_file}"
