"""Stage 11 user profile and persistent generation preferences service."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ServiceUnavailableError
from app.core.logging import get_logger
from app.models.user import User
from app.schemas.auth import UserResponse
from app.schemas.user import (
    UpdateUserPreferencesRequest,
    UpdateUserProfileRequest,
    UserPreferencesResponse,
    UserPreferencesSchema,
)
from app.services.activity_service import ActivityService

logger = get_logger(__name__)


def normalize_preferences(raw: dict | None) -> UserPreferencesSchema:
    """Parse stored user preferences safely, falling back to canonical defaults cleanly."""
    if not isinstance(raw, dict):
        return UserPreferencesSchema()
    try:
        return UserPreferencesSchema.model_validate(raw)
    except Exception:
        return UserPreferencesSchema()


class UserService:
    """Manages safe user profile display updates and persistent generation preferences."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def update_profile(
        self,
        payload: UpdateUserProfileRequest,
        current_user: User,
    ) -> UserResponse:
        """Update permitted profile display fields without exposing or mutating credentials/email."""
        changed = current_user.full_name != payload.full_name
        current_user.full_name = payload.full_name

        if changed:
            await ActivityService(self.session).record(
                user_id=current_user.id,
                event_type="profile_updated",
                resource_type="user",
                resource_id=current_user.id,
                metadata={"fields_updated": ["full_name"]},
            )
        try:
            await self.session.commit()
            await self.session.refresh(current_user)
        except Exception as exc:
            await self.session.rollback()
            logger.exception("Failed updating user profile: %s", exc)
            raise ServiceUnavailableError(
                "Could not update user profile.", error_code="DATABASE_SAVE_ERROR"
            ) from exc

        return UserResponse.model_validate(current_user)

    async def get_preferences(self, current_user: User) -> UserPreferencesResponse:
        """Return persisted generation preferences (or canonical defaults for new users)."""
        parsed = normalize_preferences(current_user.preferences_json)
        return UserPreferencesResponse(
            **parsed.model_dump(),
            updated_at=current_user.updated_at or datetime.now(timezone.utc),
        )

    async def update_preferences(
        self,
        payload: UpdateUserPreferencesRequest,
        current_user: User,
    ) -> UserPreferencesResponse:
        """Validate, merge, and persist user generation preferences in `users.preferences_json`."""
        current_prefs = normalize_preferences(current_user.preferences_json).model_dump()
        updates = payload.model_dump(exclude_unset=True)
        merged = {**current_prefs, **updates}
        validated = UserPreferencesSchema.model_validate(merged)

        current_user.preferences_json = validated.model_dump(mode="json")
        if updates:
            await ActivityService(self.session).record(
                user_id=current_user.id,
                event_type="preferences_updated",
                resource_type="user",
                resource_id=current_user.id,
                metadata={"fields_updated": sorted(updates.keys())},
            )
        try:
            await self.session.commit()
            await self.session.refresh(current_user)
        except Exception as exc:
            await self.session.rollback()
            logger.exception("Failed saving user preferences: %s", exc)
            raise ServiceUnavailableError(
                "Could not save user preferences.", error_code="DATABASE_SAVE_ERROR"
            ) from exc

        return UserPreferencesResponse(
            **validated.model_dump(),
            updated_at=current_user.updated_at or datetime.now(timezone.utc),
        )
