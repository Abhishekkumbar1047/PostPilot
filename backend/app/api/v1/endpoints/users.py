"""Stage 11 endpoints for authenticated user profile updates and persistent generation preferences."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_active_user, get_db
from app.models.user import User
from app.schemas.auth import UserResponse
from app.schemas.user import (
    UpdateUserPreferencesRequest,
    UpdateUserProfileRequest,
    UserPreferencesResponse,
)
from app.services.user_service import UserService

router = APIRouter(prefix="/users/me")


@router.patch(
    "",
    response_model=UserResponse,
    summary="Update Current User Profile",
    description="Update permitted display profile fields (`full_name`) without modifying email or credentials.",
)
async def update_my_profile(
    payload: UpdateUserProfileRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Persist safe profile display updates for the authenticated user."""
    return await UserService(db).update_profile(payload, current_user)


@router.get(
    "/preferences",
    response_model=UserPreferencesResponse,
    summary="Get User Generation Preferences",
    description="Load persisted generation defaults for the authenticated user.",
)
async def get_my_preferences(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> UserPreferencesResponse:
    """Return user's saved generation preferences or defaults."""
    return await UserService(db).get_preferences(current_user)


@router.patch(
    "/preferences",
    response_model=UserPreferencesResponse,
    summary="Update User Generation Preferences",
    description="Validate and persist default AI generation preferences for the authenticated user.",
)
async def update_my_preferences(
    payload: UpdateUserPreferencesRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> UserPreferencesResponse:
    """Persist validated user generation preferences in PostgreSQL."""
    return await UserService(db).update_preferences(payload, current_user)
