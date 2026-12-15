"""Pydantic v2 schemas for user registration, login, token refresh, and profile responses."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UserRegisterRequest(BaseModel):
    """Payload for `POST /api/v1/auth/register`."""

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        """Trim surrounding whitespace and ensure name is non-empty."""
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must contain at least 2 non-whitespace characters.")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password_complexity(cls, value: str) -> str:
        """Require at least one letter and one digit without leading/trailing-only spaces."""
        if not value.strip():
            raise ValueError("Password cannot be blank.")
        has_alpha = any(ch.isalpha() for ch in value)
        has_digit = any(ch.isdigit() for ch in value)
        if not (has_alpha and has_digit):
            raise ValueError("Password must include at least one letter and one number.")
        return value


class UserLoginRequest(BaseModel):
    """Payload for `POST /api/v1/auth/login`."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshTokenRequest(BaseModel):
    """Payload for `POST /api/v1/auth/refresh`."""

    refresh_token: str = Field(min_length=10, max_length=4096)


class UserResponse(BaseModel):
    """Safe public representation of a user (never exposes `hashed_password`)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    is_active: bool
    is_verified: bool
    role: str
    created_at: datetime
    updated_at: datetime


class TokenResponse(BaseModel):
    """JWT access and refresh token pair."""

    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Access token lifetime in seconds.")


class AuthResponse(BaseModel):
    """Combined user profile and issued token pair returned on registration."""

    user: UserResponse
    tokens: TokenResponse


class LogoutResponse(BaseModel):
    """Response payload for `POST /api/v1/auth/logout`."""

    detail: str
