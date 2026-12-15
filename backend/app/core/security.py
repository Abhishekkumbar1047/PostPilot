"""Password hashing (Argon2id), HS256 JWT tokens, and refresh-token hashing utilities."""

from __future__ import annotations

import hashlib
import hmac
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import jwt
from jwt import InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import Settings
from app.core.exceptions import UnauthorizedError

JWT_ALGORITHM: Literal["HS256"] = "HS256"

_password_hasher = PasswordHash.recommended()
# Precomputed valid Argon2id hash used to equalize login timing on unknown emails.
_DUMMY_PASSWORD_HASH = _password_hasher.hash("PostPilot-Timing-Safe-Dummy-Pass-99")


@dataclass(frozen=True, slots=True)
class IssuedToken:
    """Represents a newly minted JWT along with its persisted metadata."""

    token: str
    jti: str
    expires_at: datetime


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    try:
        return _password_hasher.verify(plain_password, hashed_password)
    except Exception:
        return False


def verify_dummy_password(plain_password: str) -> None:
    """Perform a constant-work hash check when a login email does not exist."""
    verify_password(plain_password, _DUMMY_PASSWORD_HASH)


def _require_signing_key(settings: Settings) -> str:
    """Return signing key, rejecting weak/template secrets in production or staging."""
    settings.validate_runtime_security()
    return settings.SECRET_KEY


def hash_refresh_token(raw_token: str, settings: Settings) -> str:
    """Return a keyed HMAC-SHA256 hex digest of a refresh token for DB persistence."""
    signing_key = _require_signing_key(settings)
    return hmac.new(
        signing_key.encode("utf-8"),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _create_token(
    subject: str,
    token_type: Literal["access", "refresh"],
    expires_delta: timedelta,
    settings: Settings,
    extra_claims: dict[str, Any] | None = None,
) -> IssuedToken:
    """Build an HS256-signed JWT with mandatory standard and type claims."""
    now = datetime.now(timezone.utc).replace(microsecond=0)
    expires_at = now + expires_delta
    jti = str(uuid.uuid4())
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "iss": settings.JWT_ISSUER,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": jti,
    }
    if extra_claims:
        for key, value in extra_claims.items():
            if key not in {"sub", "type", "iss", "iat", "exp", "jti"}:
                payload[key] = value

    signing_key = _require_signing_key(settings)
    encoded = jwt.encode(payload, signing_key, algorithm=JWT_ALGORITHM)
    return IssuedToken(token=encoded, jti=jti, expires_at=expires_at)


def create_access_token(
    subject: str,
    settings: Settings,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    """Create a short-lived HS256 JWT access token."""
    return _create_token(
        subject=subject,
        token_type="access",
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        settings=settings,
        extra_claims=extra_claims,
    ).token


def create_refresh_token(subject: str, settings: Settings) -> IssuedToken:
    """Create a longer-lived HS256 JWT refresh token and return its JTI and expiry."""
    return _create_token(
        subject=subject,
        token_type="refresh",
        expires_delta=timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        settings=settings,
    )


def decode_token(
    token: str,
    settings: Settings,
    *,
    expected_type: Literal["access", "refresh"],
) -> dict[str, Any]:
    """Decode and validate an HS256 JWT with strict header/algorithm/claim checks."""
    signing_key = _require_signing_key(settings)
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != JWT_ALGORITHM:
            raise UnauthorizedError("Invalid or unsupported token algorithm.")

        payload = jwt.decode(
            token,
            signing_key,
            algorithms=[JWT_ALGORITHM],
            issuer=settings.JWT_ISSUER,
            options={"require": ["exp", "iat", "sub", "type", "iss", "jti"]},
        )
    except UnauthorizedError:
        raise
    except InvalidTokenError as exc:
        raise UnauthorizedError("Invalid or expired authentication token.") from exc

    if payload.get("type") != expected_type:
        raise UnauthorizedError("Invalid authentication token type.")
    return payload
