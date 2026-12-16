"""Pydantic v2 schemas for user profile updates and persistent generation preferences."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.generation import ContentLength, GenerationModeChoice, PostFormat, WritingTone

PreferenceProviderChoice = Literal["auto", "groq", "gemini"]


class UpdateUserProfileRequest(BaseModel):
    """Restricted profile update payload (`PATCH /api/v1/users/me`). Email is immutable here."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=150)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must contain at least 2 non-whitespace characters.")
        return cleaned


class UserPreferencesSchema(BaseModel):
    """Canonical generation preferences schema persisted in `users.preferences_json`."""

    default_tone: WritingTone = "professional"
    default_post_format: PostFormat = "educational"
    default_length: ContentLength = "medium"
    default_audience: str = Field(
        default="Software Developers", min_length=2, max_length=150
    )
    default_provider: PreferenceProviderChoice = "auto"
    default_generation_mode: GenerationModeChoice = "standard"
    default_call_to_action: str | None = Field(default=None, max_length=300)
    default_keywords: list[str] = Field(default_factory=list, max_length=10)
    include_hashtags: bool = True
    include_emojis: bool = False

    @field_validator("default_audience")
    @classmethod
    def clean_audience(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Default audience must contain at least 2 characters.")
        return cleaned

    @field_validator("default_call_to_action")
    @classmethod
    def clean_cta(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("default_keywords")
    @classmethod
    def clean_keywords(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in values:
            item = raw.strip()[:60]
            lowered = item.lower()
            if item and lowered not in seen:
                seen.add(lowered)
                cleaned.append(item)
        return cleaned[:10]


class UpdateUserPreferencesRequest(BaseModel):
    """Validated partial/full update payload for `PATCH /api/v1/users/me/preferences`."""

    model_config = ConfigDict(extra="forbid")

    default_tone: WritingTone | None = None
    default_post_format: PostFormat | None = None
    default_length: ContentLength | None = None
    default_audience: str | None = Field(default=None, min_length=2, max_length=150)
    default_provider: PreferenceProviderChoice | None = None
    default_generation_mode: GenerationModeChoice | None = None
    default_call_to_action: str | None = Field(default=None, max_length=300)
    default_keywords: list[str] | None = Field(default=None, max_length=10)
    include_hashtags: bool | None = None
    include_emojis: bool | None = None

    @field_validator("default_audience")
    @classmethod
    def clean_audience(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Default audience must contain at least 2 characters.")
        return cleaned

    @field_validator("default_call_to_action")
    @classmethod
    def clean_cta(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("default_keywords")
    @classmethod
    def clean_keywords(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in values:
            item = raw.strip()[:60]
            lowered = item.lower()
            if item and lowered not in seen:
                seen.add(lowered)
                cleaned.append(item)
        return cleaned[:10]


class UserPreferencesResponse(UserPreferencesSchema):
    """Response returned by `GET` and `PATCH /api/v1/users/me/preferences`."""

    updated_at: datetime
