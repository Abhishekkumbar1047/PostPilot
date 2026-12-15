"""Authentication service with persistent refresh-token sessions, rotation, and revocation."""

from __future__ import annotations

import hmac
import uuid
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import ConflictError, ForbiddenError, UnauthorizedError
from app.core.logging import get_logger
from app.core.security import (
    IssuedToken,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_refresh_token,
    verify_dummy_password,
    verify_password,
)
from app.models.refresh_token import RefreshTokenSession
from app.models.user import User
from app.repositories.refresh_token_repository import RefreshTokenRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    AuthResponse,
    LogoutResponse,
    RefreshTokenRequest,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)

logger = get_logger(__name__)


def _as_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g., from SQLite) to UTC-aware datetimes."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class AuthService:
    """Orchestrates user authentication and persistent JWT refresh-token sessions."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.users = UserRepository(session)
        self.refresh_tokens = RefreshTokenRepository(session)

    async def _persist_refresh_session(
        self,
        *,
        user_id: uuid.UUID,
        family_id: uuid.UUID,
        issued_refresh: IssuedToken,
    ) -> None:
        record = RefreshTokenSession(
            user_id=user_id,
            family_id=family_id,
            jti=issued_refresh.jti,
            token_hash=hash_refresh_token(issued_refresh.token, self.settings),
            expires_at=issued_refresh.expires_at,
        )
        await self.refresh_tokens.add(record)

    async def _issue_token_pair(
        self,
        user: User,
        *,
        family_id: uuid.UUID | None = None,
        preissued_refresh: IssuedToken | None = None,
    ) -> TokenResponse:
        target_family = family_id or uuid.uuid4()
        issued_refresh = preissued_refresh or create_refresh_token(
            subject=str(user.id),
            settings=self.settings,
        )
        await self._persist_refresh_session(
            user_id=user.id,
            family_id=target_family,
            issued_refresh=issued_refresh,
        )
        access_token = create_access_token(
            subject=str(user.id),
            settings=self.settings,
            extra_claims={"role": user.role},
        )
        return TokenResponse(
            access_token=access_token,
            refresh_token=issued_refresh.token,
            token_type="bearer",
            expires_in=self.settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    async def _load_verified_refresh_session(
        self, raw_refresh_token: str
    ) -> tuple[RefreshTokenSession, uuid.UUID]:
        claims = decode_token(
            raw_refresh_token,
            self.settings,
            expected_type="refresh",
        )
        try:
            user_id = uuid.UUID(str(claims["sub"]))
            jti = str(claims["jti"])
        except (KeyError, ValueError) as exc:
            raise UnauthorizedError("Invalid authentication token subject.") from exc

        token_record = await self.refresh_tokens.get_by_jti(jti)
        expected_hash = hash_refresh_token(raw_refresh_token, self.settings)
        if (
            token_record is None
            or token_record.user_id != user_id
            or not hmac.compare_digest(token_record.token_hash, expected_hash)
        ):
            raise UnauthorizedError("Invalid or expired authentication token.")

        return token_record, user_id

    async def register(self, payload: UserRegisterRequest) -> AuthResponse:
        """Register a new user account and issue initial persistent session tokens."""
        normalized_email = payload.email.strip().lower()
        if await self.users.exists_by_email(normalized_email):
            raise ConflictError(
                "An account with this email already exists.",
                error_code="EMAIL_ALREADY_EXISTS",
            )

        user = User(
            email=normalized_email,
            full_name=payload.full_name,
            hashed_password=hash_password(payload.password),
            is_active=True,
            is_verified=False,
            role="user",
        )
        try:
            await self.users.add(user)
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                "An account with this email already exists.",
                error_code="EMAIL_ALREADY_EXISTS",
            ) from exc

        tokens = await self._issue_token_pair(user)
        logger.info("Registered new user account (user_id=%s)", user.id)
        return AuthResponse(
            user=UserResponse.model_validate(user),
            tokens=tokens,
        )

    async def login(self, payload: UserLoginRequest) -> TokenResponse:
        """Verify email and password and issue a fresh persistent session token pair."""
        user = await self.users.get_by_email(payload.email)
        if user is None:
            verify_dummy_password(payload.password)
            raise UnauthorizedError(
                "Invalid email or password.",
                error_code="INVALID_CREDENTIALS",
            )

        if not verify_password(payload.password, user.hashed_password):
            raise UnauthorizedError(
                "Invalid email or password.",
                error_code="INVALID_CREDENTIALS",
            )

        if not user.is_active:
            raise ForbiddenError(
                "User account is inactive.",
                error_code="INACTIVE_USER",
            )

        tokens = await self._issue_token_pair(user)
        logger.info("User login succeeded (user_id=%s)", user.id)
        return tokens

    async def refresh(self, payload: RefreshTokenRequest) -> TokenResponse:
        """Validate, atomically rotate, and detect reuse on a persistent refresh session."""
        token_record, user_id = await self._load_verified_refresh_session(payload.refresh_token)
        now = datetime.now(timezone.utc)

        user = await self.users.get_by_id(user_id)
        if user is None:
            await self.refresh_tokens.revoke_family(
                token_record.family_id, reason="invalid_user", now=now
            )
            await self.session.commit()
            raise UnauthorizedError("Invalid or expired authentication token.")

        if not user.is_active:
            await self.refresh_tokens.revoke_family(
                token_record.family_id, reason="inactive_user", now=now
            )
            await self.session.commit()
            raise ForbiddenError(
                "User account is inactive.",
                error_code="INACTIVE_USER",
            )

        if token_record.revoked_at is not None:
            if token_record.revoked_reason == "rotated":
                await self.refresh_tokens.revoke_family(
                    token_record.family_id, reason="reuse_detected", now=now
                )
                await self.session.commit()
                logger.warning(
                    "Refresh token reuse detected; revoked session family (user_id=%s, family_id=%s)",
                    user.id,
                    token_record.family_id,
                )
                raise UnauthorizedError(
                    "Refresh token reuse detected. Session has been revoked.",
                    error_code="TOKEN_REUSE_DETECTED",
                )
            raise UnauthorizedError(
                "Refresh token has been revoked.",
                error_code="TOKEN_REVOKED",
            )

        if _as_utc(token_record.expires_at) <= now:
            raise UnauthorizedError("Invalid or expired authentication token.")

        next_refresh = create_refresh_token(subject=str(user.id), settings=self.settings)
        rotated = await self.refresh_tokens.rotate_atomically(
            token_record.id,
            now=now,
            replaced_by_jti=next_refresh.jti,
        )
        if not rotated:
            await self.refresh_tokens.revoke_family(
                token_record.family_id, reason="reuse_detected", now=now
            )
            await self.session.commit()
            logger.warning(
                "Concurrent refresh race/reuse detected; revoked family (user_id=%s, family_id=%s)",
                user.id,
                token_record.family_id,
            )
            raise UnauthorizedError(
                "Refresh token reuse detected. Session has been revoked.",
                error_code="TOKEN_REUSE_DETECTED",
            )

        return await self._issue_token_pair(
            user,
            family_id=token_record.family_id,
            preissued_refresh=next_refresh,
        )

    async def logout(self, payload: RefreshTokenRequest) -> LogoutResponse:
        """Revoke the refresh-token family associated with the supplied refresh token."""
        token_record, user_id = await self._load_verified_refresh_session(payload.refresh_token)
        now = datetime.now(timezone.utc)
        await self.refresh_tokens.revoke_family(
            token_record.family_id, reason="logout", now=now
        )
        logger.info(
            "Revoked refresh session family on logout (user_id=%s, family_id=%s)",
            user_id,
            token_record.family_id,
        )
        return LogoutResponse(detail="Logged out successfully.")
