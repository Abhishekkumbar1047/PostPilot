"""Stage 6 API endpoints for AI LinkedIn post generation, regeneration, and saving."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_app_settings,
    get_current_active_user,
    get_db,
    get_embedding_service,
    get_local_lora_generator,
)
from app.core.config import Settings
from app.models.user import User
from app.schemas.generation import (
    GeneratePostRequest,
    GeneratedPostResponse,
    RegeneratePostRequest,
    UpdateGeneratedPostRequest,
)
from app.services.ai.generation_service import (
    GenerationService,
    InMemoryGenerationRateLimiter,
)
from app.services.ai.provider_factory import AIProviderFactory
from app.services.finetuning.local_inference import BaseLocalLoRAGenerator
from app.services.rag.embedding_service import BaseEmbeddingService

router = APIRouter()


def get_ai_provider_factory(
    settings: Settings = Depends(get_app_settings),
) -> AIProviderFactory:
    """Dependency returning the configured AIProviderFactory (overridable in tests)."""
    return AIProviderFactory(settings)


def get_generation_rate_limiter(
    request: Request,
    settings: Settings = Depends(get_app_settings),
) -> InMemoryGenerationRateLimiter:
    """Return process-local per-app rate limiter bound to FastAPI app.state."""
    limiter: InMemoryGenerationRateLimiter | None = getattr(
        request.app.state, "generation_rate_limiter", None
    )
    if limiter is None or limiter.max_calls_per_minute != settings.AI_GENERATION_MAX_CALLS_PER_MINUTE:
        limiter = InMemoryGenerationRateLimiter(settings.AI_GENERATION_MAX_CALLS_PER_MINUTE)
        request.app.state.generation_rate_limiter = limiter
    return limiter


@router.post(
    "/generate/single",
    response_model=GeneratedPostResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate LinkedIn Post",
    description="Generate a personalized LinkedIn post via Groq (primary) or Gemini (alternative).",
)
async def generate_single_post(
    payload: GeneratePostRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    provider_factory: AIProviderFactory = Depends(get_ai_provider_factory),
    rate_limiter: InMemoryGenerationRateLimiter = Depends(get_generation_rate_limiter),
    embedding_service: BaseEmbeddingService = Depends(get_embedding_service),
    local_lora_generator: BaseLocalLoRAGenerator = Depends(get_local_lora_generator),
) -> GeneratedPostResponse:
    """Generate and persist a LinkedIn post owned by the authenticated user."""
    service = GenerationService(
        db,
        settings,
        provider_factory=provider_factory,
        rate_limiter=rate_limiter,
        embedding_service=embedding_service,
        local_lora_generator=local_lora_generator,
    )
    return await service.generate_single(payload, current_user)


@router.post(
    "/generate/{generation_id}/regenerate",
    response_model=GeneratedPostResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Regenerate LinkedIn Post",
    description="Regenerate a LinkedIn post using stored parameters from an owned generation run.",
)
async def regenerate_post(
    generation_id: uuid.UUID,
    payload: RegeneratePostRequest | None = None,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    provider_factory: AIProviderFactory = Depends(get_ai_provider_factory),
    rate_limiter: InMemoryGenerationRateLimiter = Depends(get_generation_rate_limiter),
    embedding_service: BaseEmbeddingService = Depends(get_embedding_service),
    local_lora_generator: BaseLocalLoRAGenerator = Depends(get_local_lora_generator),
) -> GeneratedPostResponse:
    """Regenerate a post belonging to the authenticated caller."""
    service = GenerationService(
        db,
        settings,
        provider_factory=provider_factory,
        rate_limiter=rate_limiter,
        embedding_service=embedding_service,
        local_lora_generator=local_lora_generator,
    )
    return await service.regenerate(
        generation_id,
        payload or RegeneratePostRequest(),
        current_user,
    )


@router.get(
    "/posts/{post_id}",
    response_model=GeneratedPostResponse,
    summary="Get Generated Post",
    description="Retrieve a single generated post belonging strictly to the authenticated user.",
)
async def get_generated_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> GeneratedPostResponse:
    """Return an owned generated post by ID."""
    return await GenerationService(db, settings).get_owned_post(post_id, current_user)


@router.patch(
    "/posts/{post_id}",
    response_model=GeneratedPostResponse,
    summary="Edit or Save Generated Post",
    description="Edit content/hashtags and toggle saved status for an owned generated post.",
)
async def update_generated_post(
    post_id: uuid.UUID,
    payload: UpdateGeneratedPostRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> GeneratedPostResponse:
    """Edit and/or save an owned generated post."""
    return await GenerationService(db, settings).update_owned_post(
        post_id, payload, current_user
    )
