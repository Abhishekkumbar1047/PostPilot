"""Stage 5 frontend-to-backend HTTP contract, CORS, and full auth lifecycle integration tests."""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import update

from app.core.config import Settings
from app.db.base import Base
from app.main import create_application
from app.models import User


def _build_integration_client(
    tmp_path: Path,
    *,
    app_env: str = "development",
    cors_origins: str = "",
) -> TestClient:
    db_file = tmp_path / "stage5_integration.db"
    settings = Settings(
        _env_file=None,
        APP_ENV=app_env,
        SECRET_KEY="stage5-integration-test-jwt-secret-at-least-32-chars",
        DATABASE_URL=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        FRONTEND_URL="http://localhost:5173",
        CORS_ORIGINS=cors_origins,
    )
    application = create_application(settings=settings)
    client = TestClient(application)
    return client


def _ensure_tables(client: TestClient) -> None:
    async def _create() -> None:
        async with client.app.state.db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_create())


def test_stage5_full_frontend_backend_lifecycle_and_cors(tmp_path: Path) -> None:
    """Verify CORS, register, me, health, models/status, login, refresh rotation, and logout."""
    with _build_integration_client(tmp_path) as client:
        _ensure_tables(client)

        frontend_origin = "http://localhost:5173"

        # 1. Preflight OPTIONS for React Vite origin
        preflight = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": frontend_origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,authorization",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == frontend_origin
        assert preflight.headers["access-control-allow-credentials"] == "true"

        # 2. Register user (matches frontend RegisterPage contract)
        reg = client.post(
            "/api/v1/auth/register",
            headers={"Origin": frontend_origin},
            json={
                "full_name": "Stage Five User",
                "email": "Stage5.User@PostPilot.AI",
                "password": "StrongPassword123",
            },
        )
        assert reg.status_code == 201
        assert reg.headers["access-control-allow-origin"] == frontend_origin
        reg_body = reg.json()
        assert reg_body["user"]["email"] == "stage5.user@postpilot.ai"
        assert reg_body["user"]["full_name"] == "Stage Five User"
        assert "hashed_password" not in reg_body["user"]
        assert reg_body["tokens"]["token_type"] == "bearer"
        assert reg_body["tokens"]["expires_in"] > 0

        # 3. Authenticated GET /auth/me (matches session restoration contract)
        me_resp = client.get(
            "/api/v1/auth/me",
            headers={
                "Origin": frontend_origin,
                "Authorization": f"Bearer {reg_body['tokens']['access_token']}",
            },
        )
        assert me_resp.status_code == 200
        assert me_resp.json()["id"] == reg_body["user"]["id"]

        # 4. Dashboard telemetry GET /health and GET /models/status
        health_resp = client.get("/api/v1/health", headers={"Origin": frontend_origin})
        assert health_resp.status_code == 200
        health = health_resp.json()
        assert health["status"] == "ok"
        assert health["database"] == "connected"
        assert health["groq_configured"] is False
        assert health["gemini_configured"] is False

        models_resp = client.get("/api/v1/models/status", headers={"Origin": frontend_origin})
        assert models_resp.status_code == 200
        models = models_resp.json()
        assert set(models["backends"].keys()) == {"rag_groq", "rag_gemini", "local_lora"}

        # 5. Duplicate email conflict returns 409 EMAIL_ALREADY_EXISTS + CORS header
        dup_reg = client.post(
            "/api/v1/auth/register",
            headers={"Origin": frontend_origin},
            json={
                "full_name": "Duplicate User",
                "email": "stage5.user@postpilot.ai",
                "password": "StrongPassword123",
            },
        )
        assert dup_reg.status_code == 409
        assert dup_reg.headers["access-control-allow-origin"] == frontend_origin
        assert dup_reg.json()["error_code"] == "EMAIL_ALREADY_EXISTS"

        # 6. Login (matches LoginPage contract)
        login_resp = client.post(
            "/api/v1/auth/login",
            headers={"Origin": frontend_origin},
            json={"email": "stage5.user@postpilot.ai", "password": "StrongPassword123"},
        )
        assert login_resp.status_code == 200
        login_tokens = login_resp.json()
        assert login_tokens["token_type"] == "bearer"

        # 7. Refresh token rotation
        refresh_resp = client.post(
            "/api/v1/auth/refresh",
            headers={"Origin": frontend_origin},
            json={"refresh_token": login_tokens["refresh_token"]},
        )
        assert refresh_resp.status_code == 200
        rotated_tokens = refresh_resp.json()
        assert rotated_tokens["refresh_token"] != login_tokens["refresh_token"]

        # 8. Rotated access token works on /auth/me
        me_after_refresh = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {rotated_tokens['access_token']}"},
        )
        assert me_after_refresh.status_code == 200
        assert me_after_refresh.json()["email"] == "stage5.user@postpilot.ai"

        # 9. Logout revokes refresh session family
        logout_resp = client.post(
            "/api/v1/auth/logout",
            headers={"Origin": frontend_origin},
            json={"refresh_token": rotated_tokens["refresh_token"]},
        )
        assert logout_resp.status_code == 200
        assert "detail" in logout_resp.json()

        # 10. Revoked refresh token cannot be used again
        reused_after_logout = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": rotated_tokens["refresh_token"]},
        )
        assert reused_after_logout.status_code == 401
        assert reused_after_logout.json()["error_code"] == "TOKEN_REVOKED"


def test_stage5_validation_inactive_user_and_unimplemented_routes(tmp_path: Path) -> None:
    """Verify 422 envelope, 403 inactive account handling, and Stage 6-10 404 boundaries."""
    with _build_integration_client(tmp_path) as client:
        _ensure_tables(client)

        # Pydantic 422 error envelope consumed by frontend apiClient.extractFieldErrors
        invalid_reg = client.post(
            "/api/v1/auth/register",
            json={"full_name": "A", "email": "not-an-email", "password": "short"},
        )
        assert invalid_reg.status_code == 422
        err_payload = invalid_reg.json()
        assert err_payload["error_code"] == "VALIDATION_ERROR"
        assert isinstance(err_payload["errors"], list) and len(err_payload["errors"]) >= 1
        locs = {tuple(item["loc"]) for item in err_payload["errors"]}
        assert ("body", "email") in locs or ("body", "full_name") in locs

        # Register, deactivate account directly in DB, and verify 403 on login and /auth/me
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Inactive Tester",
                "email": "inactive@postpilot.ai",
                "password": "StrongPassword123",
            },
        )
        assert reg.status_code == 201
        access_token = reg.json()["tokens"]["access_token"]

        async def _deactivate() -> None:
            async with client.app.state.db.session_factory() as session:
                await session.execute(
                    update(User)
                    .where(User.email == "inactive@postpilot.ai")
                    .values(is_active=False)
                )
                await session.commit()

        asyncio.run(_deactivate())

        inactive_login = client.post(
            "/api/v1/auth/login",
            json={"email": "inactive@postpilot.ai", "password": "StrongPassword123"},
        )
        assert inactive_login.status_code == 403
        assert inactive_login.json()["error_code"] == "INACTIVE_USER"

        inactive_me = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert inactive_me.status_code == 403
        assert inactive_me.json()["error_code"] == "INACTIVE_USER"

        # Stage 6 generation route requires authentication (never leaks content or 500)
        unauth_gen = client.post("/api/v1/generate/single", json={})
        assert unauth_gen.status_code == 401
        assert unauth_gen.json()["error_code"] == "UNAUTHORIZED"

        # Future-stage routes cleanly return HTTP 404 JSON envelope (never 500 or mock payloads)
        for future_path, method in (
            ("/api/v1/posts", "GET"),
            ("/api/v1/exemplars", "GET"),
            ("/api/v1/evaluations/summary", "GET"),
        ):
            resp = client.request(method, future_path)
            assert resp.status_code == 404
            assert resp.json()["error_code"] == "HTTP_404"
