"""Comprehensive authentication, HS256 enforcement, persistent refresh-token, and safety tests."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import Settings
from app.core.exceptions import UnauthorizedError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.db.base import Base
from app.main import create_application
from app.models import PersonaProfile, RefreshTokenSession, User


def _make_auth_client(tmp_path: Path, **setting_overrides: object) -> tuple[TestClient, Settings]:
    db_file = tmp_path / "auth_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        SECRET_KEY="test-jwt-signing-secret-key-at-least-32-chars",
        DATABASE_URL=db_url,
        **setting_overrides,
    )
    app = create_application(settings=settings)
    client = TestClient(app)
    return client, settings


def _init_schema(client: TestClient) -> None:
    async def _create() -> None:
        async with client.app.state.db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_create())


def test_password_hashing_and_verification() -> None:
    """Argon2id hashes passwords uniquely and verifies safely."""
    raw = "StrongPass123"
    hashed1 = hash_password(raw)
    hashed2 = hash_password(raw)
    assert hashed1 != raw
    assert hashed1 != hashed2
    assert verify_password(raw, hashed1) is True
    assert verify_password("WrongPass123", hashed1) is False
    assert verify_password(raw, "not-a-valid-hash") is False


def test_strict_hs256_enforcement_and_type_isolation() -> None:
    """Enforce HS256-only in Settings & JWT decode; reject HS384, HS512, alg=none, and type swaps."""
    for bad_alg in ("HS384", "HS512", "RS256", "none"):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, JWT_ALGORITHM=bad_alg)

    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        SECRET_KEY="test-jwt-signing-secret-key-with-at-least-64-bytes-for-hmac-tests",
    )
    access = create_access_token("user-123", settings)
    issued_refresh = create_refresh_token("user-123", settings)

    assert jwt.get_unverified_header(access)["alg"] == "HS256"
    assert jwt.get_unverified_header(issued_refresh.token)["alg"] == "HS256"

    claims = decode_token(access, settings, expected_type="access")
    assert claims["sub"] == "user-123"
    assert claims["type"] == "access"

    with pytest.raises(UnauthorizedError):
        decode_token(access, settings, expected_type="refresh")

    with pytest.raises(UnauthorizedError):
        decode_token(issued_refresh.token, settings, expected_type="access")

    base_payload = {
        "sub": "user-123",
        "type": "access",
        "iss": settings.JWT_ISSUER,
        "iat": int(datetime.now(timezone.utc).timestamp()),
        "exp": int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp()),
        "jti": "jti-1",
    }
    for disallowed_alg, key in (("none", ""), ("HS384", settings.SECRET_KEY), ("HS512", settings.SECRET_KEY)):
        token = jwt.encode(base_payload, key, algorithm=disallowed_alg)
        with pytest.raises(UnauthorizedError):
            decode_token(token, settings, expected_type="access")


def test_production_and_staging_reject_placeholder_secret_key() -> None:
    """Production and staging refuse to sign or decode tokens with placeholder SECRET_KEY."""
    for env in ("production", "staging"):
        bad = Settings(
            _env_file=None,
            APP_ENV=env,
            SECRET_KEY="change-me-to-a-secure-random-string",
        )
        with pytest.raises(RuntimeError, match="SECRET_KEY"):
            create_access_token("user-1", bad)

        with pytest.raises(RuntimeError, match="SECRET_KEY"):
            decode_token("anything", bad, expected_type="access")


def test_startup_secret_validation_by_environment(caplog: pytest.LogCaptureFixture) -> None:
    """Fail fast at startup for weak/missing secrets in prod/staging; allow dev/test."""
    valid_secret = "ValidStrongProdSecretKey-AtLeast32Chars!"

    for env in ("production", "staging"):
        # Valid secret starts cleanly
        good_settings = Settings(
            _env_file=None,
            APP_ENV=env,
            SECRET_KEY=valid_secret,
            POSTGRES_HOST="127.0.0.1",
            POSTGRES_PORT=59999,
            DB_HEALTH_TIMEOUT=0.1,
        )
        with TestClient(create_application(settings=good_settings)) as client:
            assert client.get("/api/v1/health").status_code == 200

        # Empty, placeholder, short, or low-entropy secrets fail fast before serving requests
        bad_secrets = [
            "",
            "change-me-to-a-secure-random-string",
            "short-secret-key",
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        ]
        for bad_secret in bad_secrets:
            bad_settings = Settings(_env_file=None, APP_ENV=env, SECRET_KEY=bad_secret)
            with caplog.at_level(logging.INFO):
                with pytest.raises(RuntimeError, match="SECRET_KEY") as exc_info:
                    with TestClient(create_application(settings=bad_settings)):
                        pass
            if bad_secret:
                assert bad_secret not in str(exc_info.value)
                assert bad_secret not in "\n".join(r.getMessage() for r in caplog.records)

    # Development and test preserve existing default SECRET_KEY behaviour
    for non_strict_env in ("development", "test"):
        dev_settings = Settings(
            _env_file=None,
            APP_ENV=non_strict_env,
            POSTGRES_HOST="127.0.0.1",
            POSTGRES_PORT=59999,
            DB_HEALTH_TIMEOUT=0.1,
        )
        with TestClient(create_application(settings=dev_settings)) as client:
            assert client.get("/api/v1/health").status_code == 200


def test_persistent_refresh_rotation_reuse_detection_and_logout(tmp_path: Path) -> None:
    """Verify DB hash storage, rotation, reuse family revocation, and logout revocation."""
    client, _settings = _make_auth_client(tmp_path)
    with client:
        _init_schema(client)

        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "Alice.Engineer@Example.com",
                "full_name": "  Alice Engineer  ",
                "password": "SecurePassword1",
            },
        )
        assert reg.status_code == 201
        reg_data = reg.json()
        assert reg_data["user"]["email"] == "alice.engineer@example.com"
        assert reg_data["user"]["full_name"] == "Alice Engineer"
        assert "hashed_password" not in reg_data["user"]
        assert "SecurePassword1" not in reg.text
        assert reg_data["tokens"]["token_type"] == "bearer"

        # Duplicate email (case-insensitive) -> 409 Conflict
        dup = client.post(
            "/api/v1/auth/register",
            json={
                "email": "alice.engineer@example.com",
                "full_name": "Alice Duplicate",
                "password": "SecurePassword1",
            },
        )
        assert dup.status_code == 409
        assert dup.json()["error_code"] == "EMAIL_ALREADY_EXISTS"

        # Login creates a fresh persistent RefreshTokenSession storing hash (never raw token)
        login = client.post(
            "/api/v1/auth/login",
            json={
                "email": "ALICE.ENGINEER@example.com",
                "password": "SecurePassword1",
            },
        )
        assert login.status_code == 200
        tokens1 = login.json()
        access1 = tokens1["access_token"]
        refresh1 = tokens1["refresh_token"]
        jti1 = jwt.decode(refresh1, options={"verify_signature": False})["jti"]

        async def _get_session_by_jti(jti: str) -> RefreshTokenSession | None:
            async for session in client.app.state.db.session():
                return await session.scalar(
                    select(RefreshTokenSession).where(RefreshTokenSession.jti == jti)
                )
            return None

        row1 = asyncio.run(_get_session_by_jti(jti1))
        assert row1 is not None
        assert row1.token_hash != refresh1
        assert len(row1.token_hash) == 64
        assert row1.revoked_at is None

        # GET /auth/me works with access token, rejects refresh token
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access1}"})
        assert me.status_code == 200
        assert me.json()["email"] == "alice.engineer@example.com"
        assert (
            client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {refresh1}"}).status_code
            == 401
        )

        # Rotate refresh1 -> refresh2
        refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
        assert refreshed.status_code == 200
        tokens2 = refreshed.json()
        refresh2 = tokens2["refresh_token"]
        jti2 = jwt.decode(refresh2, options={"verify_signature": False})["jti"]
        assert jti2 != jti1

        row1_after = asyncio.run(_get_session_by_jti(jti1))
        row2 = asyncio.run(_get_session_by_jti(jti2))
        assert row1_after is not None and row1_after.revoked_at is not None
        assert row1_after.revoked_reason == "rotated"
        assert row1_after.replaced_by_jti == jti2
        assert row2 is not None and row2.family_id == row1_after.family_id
        assert row2.revoked_at is None

        # Replaying already-rotated refresh1 triggers reuse detection and revokes the whole family!
        replay = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
        assert replay.status_code == 401
        assert replay.json()["error_code"] == "TOKEN_REUSE_DETECTED"

        row2_after_reuse = asyncio.run(_get_session_by_jti(jti2))
        assert row2_after_reuse is not None
        assert row2_after_reuse.revoked_at is not None
        assert row2_after_reuse.revoked_reason == "reuse_detected"

        # Subsequent use of refresh2 is also rejected because its family was revoked
        victim_attempt = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh2})
        assert victim_attempt.status_code == 401
        assert victim_attempt.json()["error_code"] == "TOKEN_REVOKED"

        # New login + logout revokes session family
        login2 = client.post(
            "/api/v1/auth/login",
            json={"email": "alice.engineer@example.com", "password": "SecurePassword1"},
        )
        refresh3 = login2.json()["refresh_token"]
        logout_resp = client.post("/api/v1/auth/logout", json={"refresh_token": refresh3})
        assert logout_resp.status_code == 200
        assert logout_resp.json()["detail"] == "Logged out successfully."

        after_logout = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh3})
        assert after_logout.status_code == 401
        assert after_logout.json()["error_code"] == "TOKEN_REVOKED"


def test_concurrent_refresh_allows_at_most_one_winner(tmp_path: Path) -> None:
    """Concurrent HTTP refresh requests with the same token allow only one winner."""
    import httpx

    client, _settings = _make_auth_client(tmp_path)
    with client:
        _init_schema(client)
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "race@example.com",
                "full_name": "Race Tester",
                "password": "RacePassword1",
            },
        )
        refresh_token = reg.json()["tokens"]["refresh_token"]

        async def _run_concurrent() -> list[tuple[int, str | None]]:
            transport = httpx.ASGITransport(app=client.app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://testserver"
            ) as async_client:
                r1, r2 = await asyncio.gather(
                    async_client.post(
                        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
                    ),
                    async_client.post(
                        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
                    ),
                )
                return [
                    (r.status_code, r.json().get("error_code"))
                    for r in (r1, r2)
                ]

        outcomes = asyncio.run(_run_concurrent())
        statuses = [status for status, _ in outcomes]
        assert statuses.count(200) == 1
        assert statuses.count(401) == 1
        error_codes = [code for status, code in outcomes if status == 401]
        assert error_codes[0] in {"TOKEN_REUSE_DETECTED", "TOKEN_REVOKED"}


def test_expired_and_inactive_and_deleted_user_refresh_rejected(tmp_path: Path) -> None:
    """Expired DB sessions, inactive users, and deleted users cannot refresh."""
    client, _settings = _make_auth_client(tmp_path)
    with client:
        _init_schema(client)
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "bob@example.com",
                "full_name": "Bob Builder",
                "password": "Password1",
            },
        )
        assert reg.status_code == 201
        access = reg.json()["tokens"]["access_token"]
        refresh = reg.json()["tokens"]["refresh_token"]
        jti = jwt.decode(refresh, options={"verify_signature": False})["jti"]

        # Force DB session row expiry in the past
        async def _expire_session() -> None:
            async for session in client.app.state.db.session():
                row = await session.scalar(
                    select(RefreshTokenSession).where(RefreshTokenSession.jti == jti)
                )
                assert row is not None
                row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)

        asyncio.run(_expire_session())
        expired_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
        assert expired_resp.status_code == 401

        # Fresh login then deactivate user -> /login, /me, and /refresh all blocked with 403
        login2 = client.post(
            "/api/v1/auth/login",
            json={"email": "bob@example.com", "password": "Password1"},
        )
        refresh_active = login2.json()["refresh_token"]

        async def _deactivate() -> None:
            async for session in client.app.state.db.session():
                user = await session.scalar(select(User).where(User.email == "bob@example.com"))
                assert user is not None
                user.is_active = False

        asyncio.run(_deactivate())

        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "bob@example.com", "password": "Password1"},
            ).status_code
            == 403
        )
        assert (
            client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"}).status_code
            == 403
        )
        inactive_refresh = client.post(
            "/api/v1/auth/refresh", json={"refresh_token": refresh_active}
        )
        assert inactive_refresh.status_code == 403
        assert inactive_refresh.json()["error_code"] == "INACTIVE_USER"

        # Unknown/wrong password return uniform 401
        wrong_pw = client.post(
            "/api/v1/auth/login",
            json={"email": "bob@example.com", "password": "WrongPassword1"},
        )
        unknown_email = client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@example.com", "password": "WrongPassword1"},
        )
        assert wrong_pw.status_code == 401
        assert unknown_email.status_code == 401
        assert wrong_pw.json() == unknown_email.json()


def test_user_persona_relationship_and_auth_logs_mask_secrets(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """User -> PersonaProfile nullable ownership works and logs never contain secrets."""
    client, settings = _make_auth_client(tmp_path)
    with client:
        _init_schema(client)
        with caplog.at_level(logging.INFO):
            reg = client.post(
                "/api/v1/auth/register",
                json={
                    "email": "owner@example.com",
                    "full_name": "Persona Owner",
                    "password": "MySecretPassword9",
                },
            )
            assert reg.status_code == 201
            user_id = reg.json()["user"]["id"]

            async def _link_persona() -> None:
                async for session in client.app.state.db.session():
                    user = await session.scalar(
                        select(User).where(User.email == "owner@example.com")
                    )
                    assert user is not None
                    persona = PersonaProfile(
                        user_id=user.id,
                        name="Owned Persona",
                        role_title="Founder",
                        industry="AI",
                        tone_tags=["candid"],
                        hook_style="story",
                        formatting_rules={},
                    )
                    session.add(persona)

            asyncio.run(_link_persona())

        async def _verify_link() -> None:
            async for session in client.app.state.db.session():
                p = await session.scalar(
                    select(PersonaProfile).where(PersonaProfile.name == "Owned Persona")
                )
                assert p is not None
                assert str(p.user_id) == user_id

        asyncio.run(_verify_link())

    log_text = "\n".join(r.getMessage() for r in caplog.records)
    assert "MySecretPassword9" not in log_text
    assert settings.SECRET_KEY not in log_text
    assert reg.json()["tokens"]["access_token"] not in log_text
    assert reg.json()["tokens"]["refresh_token"] not in log_text
