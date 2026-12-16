"""Stage 11 service for owned post history, search/filter/sort, favorites & safe deletion."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import ForbiddenError, NotFoundError, ServiceUnavailableError
from app.core.logging import get_logger
from app.models.generation import GeneratedPost
from app.models.user import User
from app.repositories.generation_repository import GenerationRepository
from app.schemas.generation import (
    DeletePostResponse,
    GeneratedPostResponse,
    PaginatedPostsResponse,
)
from app.services.activity_service import ActivityService
from app.services.ai.generation_service import to_generated_post_response

logger = get_logger(__name__)


class PostService:
    """Manages post history queries, idempotent favorites, and provenance-preserving deletion."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.repo = GenerationRepository(session)

    async def _require_owned_active_post(
        self, post_id: uuid.UUID, current_user: User
    ) -> GeneratedPost:
        post = await self.repo.get_post_with_run(post_id, include_deleted=False)
        if post is None:
            raise NotFoundError("Generated post not found.", error_code="POST_NOT_FOUND")
        if post.user_id != current_user.id:
            raise ForbiddenError(
                "You do not have permission to access this generated post.",
                error_code="POST_ACCESS_DENIED",
            )
        return post

    async def list_history(
        self,
        current_user: User,
        *,
        search: str | None = None,
        tone: str | None = None,
        post_format: str | None = None,
        provider: str | None = None,
        generation_mode: str | None = None,
        is_saved: bool | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort_by: str = "newest",
        page: int = 1,
        page_size: int = 10,
    ) -> PaginatedPostsResponse:
        """List paginated, filtered, and sorted generated posts owned by `current_user`."""
        bounded_page = max(1, page)
        bounded_size = max(1, min(50, page_size))

        rows, total = await self.repo.list_user_posts(
            current_user.id,
            search=search,
            tone=tone,
            post_format=post_format,
            provider=provider,
            generation_mode=generation_mode,
            is_saved=is_saved,
            date_from=date_from,
            date_to=date_to,
            sort_by=sort_by,
            page=bounded_page,
            page_size=bounded_size,
        )
        items = [to_generated_post_response(row, row.generation_run) for row in rows]
        has_next = (bounded_page * bounded_size) < total
        has_prev = bounded_page > 1
        return PaginatedPostsResponse(
            items=items,
            total=total,
            page=bounded_page,
            page_size=bounded_size,
            has_next=has_next,
            has_prev=has_prev,
        )

    async def set_favorite(
        self,
        post_id: uuid.UUID,
        *,
        is_favorite: bool,
        current_user: User,
    ) -> GeneratedPostResponse:
        """Idempotently set or clear favorite (`is_saved`) status on an owned post."""
        post = await self._require_owned_active_post(post_id, current_user)
        changed = post.is_saved != is_favorite
        post.is_saved = is_favorite

        if changed:
            await ActivityService(self.session).record(
                user_id=current_user.id,
                event_type="post_favorited" if is_favorite else "post_unfavorited",
                resource_type="generated_post",
                resource_id=post.id,
                metadata={"topic": post.topic},
            )
        try:
            await self.session.commit()
            await self.session.refresh(post)
        except Exception as exc:
            await self.session.rollback()
            logger.exception("Failed updating favorite state: %s", exc)
            raise ServiceUnavailableError(
                "Could not update post favorite status.",
                error_code="DATABASE_SAVE_ERROR",
            ) from exc

        return to_generated_post_response(post, post.generation_run)

    async def soft_delete_post(
        self,
        post_id: uuid.UUID,
        current_user: User,
    ) -> DeletePostResponse:
        """Soft-delete an owned post via `deleted_at` while preserving parent runs/evaluations."""
        post = await self._require_owned_active_post(post_id, current_user)
        now = datetime.now(timezone.utc)
        post.deleted_at = now

        await ActivityService(self.session).record(
            user_id=current_user.id,
            event_type="post_deleted",
            resource_type="generated_post",
            resource_id=post.id,
            dedup_key=f"del:{post.id}",
            metadata={"topic": post.topic},
        )
        try:
            await self.session.commit()
        except Exception as exc:
            await self.session.rollback()
            logger.exception("Failed soft-deleting post: %s", exc)
            raise ServiceUnavailableError(
                "Could not delete generated post.",
                error_code="DATABASE_SAVE_ERROR",
            ) from exc

        return DeletePostResponse(
            post_id=post.id,
            deleted=True,
            detail="Generated post removed from history while preserving generation provenance.",
        )
