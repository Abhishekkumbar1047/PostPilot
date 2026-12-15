"""Comprehensive database unit & integration tests using an isolated async SQLite DB."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db
from app.core.config import Settings
from app.db.base import Base
from app.db.init_db import seed_default_personas, verify_database_connection
from app.db.session import DatabaseManager, build_async_engine
from app.main import create_application
from app.models import (
    ComparisonSession,
    EvaluationFeedback,
    ExemplarPost,
    GeneratedPost,
    GenerationRun,
    PersonaProfile,
    RetrievalLog,
)
from app.repositories import BaseRepository


def test_database_url_construction_and_masking() -> None:
    """URL builders construct async/sync PostgreSQL URLs and mask passwords."""
    from sqlalchemy.engine import make_url

    settings = Settings(
        _env_file=None,
        POSTGRES_HOST="db.internal",
        POSTGRES_PORT=5433,
        POSTGRES_DB="postpilot_prod",
        POSTGRES_USER="pp_user",
        POSTGRES_PASSWORD="SecretDbPassword!123",
    )
    assert settings.effective_database_url == (
        "postgresql+asyncpg://pp_user:SecretDbPassword%21123@db.internal:5433/postpilot_prod"
    )
    assert settings.effective_database_url_sync == (
        "postgresql+psycopg2://pp_user:SecretDbPassword%21123@db.internal:5433/postpilot_prod"
    )
    assert make_url(settings.effective_database_url).password == "SecretDbPassword!123"
    masked = settings.masked_database_url
    assert "SecretDbPassword" not in masked
    assert "db.internal:5433/postpilot_prod" in masked


def test_database_pool_settings_validation() -> None:
    """Pool size and timeout bounds are enforced by Settings."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, DB_POOL_SIZE=0)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, DB_CONNECT_TIMEOUT=0)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, DB_HEALTH_TIMEOUT=0.01)


def test_postgresql_async_engine_configuration() -> None:
    """PostgreSQL async engine applies pool and asyncpg timeout settings without connecting."""
    settings = Settings(
        _env_file=None,
        DB_POOL_SIZE=7,
        DB_MAX_OVERFLOW=3,
        DB_POOL_TIMEOUT=15,
        DB_POOL_RECYCLE=900,
        DB_CONNECT_TIMEOUT=4,
    )
    engine = build_async_engine(settings)
    assert engine.dialect.name == "postgresql"
    assert engine.pool.size() == 7
    assert engine.pool._max_overflow == 3
    assert engine.sync_engine.pool._timeout == 15


@pytest.fixture
async def isolated_db(tmp_path: Path) -> DatabaseManager:
    """Provision an isolated async SQLite database initialized with ORM metadata."""
    db_file = tmp_path / "test_postpilot.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    settings = Settings(_env_file=None, APP_ENV="test", DATABASE_URL=db_url)
    manager = DatabaseManager()
    manager.initialize(settings, database_url=db_url)
    assert manager.engine is not None
    async with manager.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield manager
    await manager.dispose()


async def test_session_commit_and_rollback_cleanup(isolated_db: DatabaseManager) -> None:
    """DatabaseManager.session commits valid writes and rolls back on exceptions."""
    assert await verify_database_connection(isolated_db) is True

    async for session in isolated_db.session():
        persona = PersonaProfile(
            name="Committed Persona",
            role_title="Engineer",
            industry="Software",
            tone_tags=["candid"],
            hook_style="question",
            formatting_rules={"max_hashtags": 3},
        )
        session.add(persona)

    async for session in isolated_db.session():
        found = await session.scalar(
            select(PersonaProfile).where(PersonaProfile.name == "Committed Persona")
        )
        assert found is not None

    with pytest.raises(RuntimeError, match="force rollback"):
        async for session in isolated_db.session():
            session.add(
                PersonaProfile(
                    name="Rolled Back Persona",
                    role_title="PM",
                    industry="Tech",
                    tone_tags=["clear"],
                    hook_style="story",
                    formatting_rules={},
                )
            )
            raise RuntimeError("force rollback")

    async for session in isolated_db.session():
        missing = await session.scalar(
            select(PersonaProfile).where(PersonaProfile.name == "Rolled Back Persona")
        )
        assert missing is None


async def test_orm_models_constraints_and_relationships(isolated_db: DatabaseManager) -> None:
    """Verify all 7 models, PKs, unique constraints, FKs, check constraints, and repo."""
    # Seed default personas idempotently
    async for session in isolated_db.session():
        inserted = await seed_default_personas(session)
        assert inserted == 1
        inserted_again = await seed_default_personas(session)
        assert inserted_again == 0

    async for session in isolated_db.session():
        repo = BaseRepository(session, PersonaProfile)
        assert await repo.count() == 1
        persona = (await repo.list_all())[0]
        assert isinstance(persona.id, uuid.UUID)

        exemplar = ExemplarPost(
            persona_id=persona.id,
            source_type="synthetic",
            dataset_name="postpilot_synthetic_v1",
            post_format="technical_breakdown",
            topic_category="Backend",
            content="Sample exemplar LinkedIn post content.",
            word_count=5,
            faiss_vector_id=0,
            metadata_json={"topic": "FastAPI"},
        )
        session.add(exemplar)
        await session.flush()

        comp = ComparisonSession(
            persona_id=persona.id,
            topic="Async SQLAlchemy pools",
            key_points=["Pool sizing", "Pre-ping"],
            post_format="technical_breakdown",
            target_length="medium",
        )
        session.add(comp)
        await session.flush()

        run = GenerationRun(
            comparison_session_id=comp.id,
            persona_id=persona.id,
            strategy="rag_few_shot",
            provider="groq",
            model_name="llama-3.1-8b-instant",
            prompt_template_version="v1",
            final_prompt="System + Exemplar + User",
            latency_ms=420,
            prompt_tokens=180,
            completion_tokens=95,
            status="completed",
        )
        session.add(run)
        await session.flush()

        post = GeneratedPost(
            generation_run_id=run.id,
            content="Generated post body.",
            word_count=3,
            char_count=20,
            has_hook=True,
            has_cta=True,
            hashtag_count=2,
            readability_score=65.0,
            is_saved=True,
        )
        session.add(post)
        await session.flush()

        comp.winning_post_id = post.id

        rlog = RetrievalLog(
            generation_run_id=run.id,
            exemplar_post_id=exemplar.id,
            rank_position=1,
            similarity_score=0.91,
        )
        feedback = EvaluationFeedback(
            generated_post_id=post.id,
            comparison_session_id=comp.id,
            overall_rating=5,
            hook_quality=4,
            tone_alignment=5,
            naturalness=5,
            is_preferred_winner=True,
            comments="Strong hook",
        )
        session.add_all([rlog, feedback])
        await session.flush()

        assert await post.awaitable_attrs.generation_run is run
        assert len(await run.awaitable_attrs.retrieval_logs) == 1
        assert len(await post.awaitable_attrs.evaluation_feedbacks) == 1

    # Unique constraint check on persona_profiles.name
    with pytest.raises(IntegrityError):
        async for session in isolated_db.session():
            session.add(
                PersonaProfile(
                    name="Pragmatic Staff Engineer",
                    role_title="Dup",
                    industry="Dup",
                    tone_tags=[],
                    hook_style="dup",
                    formatting_rules={},
                )
            )
            await session.flush()

    # Foreign key constraint check on generation_runs.persona_id
    with pytest.raises(IntegrityError):
        async for session in isolated_db.session():
            session.add(
                GenerationRun(
                    persona_id=uuid.uuid4(),
                    strategy="rag_few_shot",
                    provider="groq",
                    model_name="llama-3.1-8b-instant",
                    prompt_template_version="v1",
                    final_prompt="prompt",
                )
            )
            await session.flush()

    # CheckConstraint 1..5 on evaluation_feedback.overall_rating
    with pytest.raises(IntegrityError):
        async for session in isolated_db.session():
            post_row = await session.scalar(select(GeneratedPost))
            assert post_row is not None
            session.add(
                EvaluationFeedback(
                    generated_post_id=post_row.id,
                    overall_rating=6,
                    hook_quality=5,
                    tone_alignment=5,
                    naturalness=5,
                )
            )
            await session.flush()


def test_fastapi_get_db_dependency_and_health_integration(tmp_path: Path) -> None:
    """FastAPI lifespan, get_db dependency, transaction rollback, and /health work end-to-end."""
    db_file = tmp_path / "api_integration.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL=db_url,
    )
    app = create_application(settings=settings)

    @app.post("/_test/personas")
    async def create_persona_route(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
        p = PersonaProfile(
            name="API Route Persona",
            role_title="Staff Engineer",
            industry="AI",
            tone_tags=["direct"],
            hook_style="metric",
            formatting_rules={},
        )
        db.add(p)
        await db.flush()
        return {"id": str(p.id), "name": p.name}

    @app.post("/_test/personas-fail")
    async def fail_persona_route(db: AsyncSession = Depends(get_db)) -> None:
        db.add(
            PersonaProfile(
                name="Should Rollback",
                role_title="Staff Engineer",
                industry="AI",
                tone_tags=[],
                hook_style="story",
                formatting_rules={},
            )
        )
        await db.flush()
        raise RuntimeError("boom after flush")

    with TestClient(app, raise_server_exceptions=False) as client:
        # Ensure schema exists in isolated SQLite DB via app's initialized engine
        import asyncio

        async def _create_schema() -> None:
            async with app.state.db.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

        asyncio.run(_create_schema())

        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["database"] == "connected"

        created = client.post("/_test/personas")
        assert created.status_code == 200
        assert created.json()["name"] == "API Route Persona"

        failed = client.post("/_test/personas-fail")
        assert failed.status_code == 500

        async def _verify_rows() -> list[str]:
            async for session in app.state.db.session():
                rows = (await session.scalars(select(PersonaProfile.name))).all()
                return list(rows)
            return []

        names = asyncio.run(_verify_rows())
        assert names == ["API Route Persona"]


def test_health_and_get_db_when_database_unavailable() -> None:
    """Unavailable DB keeps startup alive, returns disconnected on /health, and 503 on uninit."""
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        POSTGRES_HOST="127.0.0.1",
        POSTGRES_PORT=59999,
        DB_CONNECT_TIMEOUT=1,
        DB_HEALTH_TIMEOUT=0.2,
    )
    app = create_application(settings=settings)

    @app.get("/_test/needs-db")
    async def needs_db(_db: AsyncSession = Depends(get_db)) -> dict[str, bool]:
        return {"ok": True}

    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.json()["database"] == "disconnected"

        # Simulate uninitialized DatabaseManager -> 503 SERVICE_UNAVAILABLE envelope
        app.state.db.engine = None
        app.state.db.session_factory = None
        resp = client.get("/_test/needs-db")
        assert resp.status_code == 503
        assert resp.json()["error_code"] == "DATABASE_UNAVAILABLE"
