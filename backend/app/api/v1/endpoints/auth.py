"""Authentication endpoints: register, login, refresh, and current user profile."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_app_settings, get_current_active_user, get_db
from app.core.config import Settings
from app.models.user import User
from app.schemas.auth import (
    AuthResponse,
    LogoutResponse,
    RefreshTokenRequest,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth")


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register User",
    description="Create a new user account and issue access and refresh JWT tokens.",
)
async def register(
    payload: UserRegisterRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AuthResponse:
    """Register a new PostPilot user account."""
    return await AuthService(db, settings).register(payload)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Login",
    description="Authenticate user credentials and issue access and refresh JWT tokens.",
)
async def login(
    payload: UserLoginRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> TokenResponse:
    """Authenticate with email and password."""
    return await AuthService(db, settings).login(payload)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Refresh Tokens",
    description="Exchange a valid refresh token for a fresh access and refresh token pair.",
)
async def refresh_tokens(
    payload: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> TokenResponse:
    """Refresh JWT tokens using a valid refresh token."""
    return await AuthService(db, settings).refresh(payload)


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Logout",
    description="Revoke the current refresh-token session family.",
)
async def logout(
    payload: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> LogoutResponse:
    """Revoke the caller's refresh-token session family."""
    return await AuthService(db, settings).logout(payload)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Current User Profile",
    description="Return the authenticated user's profile using the Bearer access token.",
)
async def read_current_user(
    current_user: User = Depends(get_current_active_user),
) -> UserResponse:
    """Return the authenticated caller's profile."""
    return UserResponse.model_validate(current_user)
