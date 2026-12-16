"""Stage 11 endpoints for post history, search/filtering/sorting, favorites & deletion."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_app_settings, get_current_active_user, get_db
from app.core.config import Settings
from app.models.user import User
from app.schemas.generation import (
    AIProviderChoice,
    DeletePostResponse,
    GeneratedPostResponse,
    GenerationModeChoice,
    PaginatedPostsResponse,
    PostSortBy,
)
from app.services.post_service import PostService

router = APIRouter(prefix="/posts")


@router.get(
    "/history",
    response_model=PaginatedPostsResponse,
    summary="List Generated Post History",
    description="Search, filter, sort, and paginate generated posts strictly owned by the authenticated caller.",
)
async def list_post_history(
    search: str | None = Query(default=None, max_length=200),
    tone: str | None = Query(default=None, max_length=64),
    post_format: str | None = Query(default=None, max_length=64),
    provider: AIProviderChoice | None = Query(default=None),
    generation_mode: GenerationModeChoice | None = Query(default=None),
    is_saved: bool | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    sort_by: PostSortBy = Query(default="newest"),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PaginatedPostsResponse:
    """Return user-scoped paginated post history with search/filter/sort parameters."""
    return await PostService(db, settings).list_history(
        current_user,
        search=search,
        tone=tone,
        post_format=post_format,
        provider=provider,
        generation_mode=generation_mode,
        is_saved=is_saved,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/{post_id}/favorite",
    response_model=GeneratedPostResponse,
    summary="Favorite Generated Post",
    description="Idempotently mark an owned generated post as a favorite.",
)
async def favorite_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> GeneratedPostResponse:
    """Add post to user's favorites."""
    return await PostService(db, settings).set_favorite(
        post_id, is_favorite=True, current_user=current_user
    )


@router.delete(
    "/{post_id}/favorite",
    response_model=GeneratedPostResponse,
    summary="Unfavorite Generated Post",
    description="Idempotently remove an owned generated post from favorites.",
)
async def unfavorite_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> GeneratedPostResponse:
    """Remove post from user's favorites."""
    return await PostService(db, settings).set_favorite(
        post_id, is_favorite=False, current_user=current_user
    )


@router.delete(
    "/{post_id}",
    response_model=DeletePostResponse,
    summary="Delete Generated Post",
    description="Soft-delete an owned post while safely preserving generation/evaluation provenance.",
)
async def delete_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DeletePostResponse:
    """Remove a post owned strictly by `current_user` from active history."""
    return await PostService(db, settings).soft_delete_post(post_id, current_user)
