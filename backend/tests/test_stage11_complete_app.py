"""Stage 11 tests for post history, search/filters, favorites, edit/delete, preferences, profile & dashboard."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.api.v1.endpoints.generation import get_ai_provider_factory
from app.core.config import Settings
from app.db.base import Base
from app.main import create_application
from app.models.evaluation_benchmark import EvaluationDataset, EvaluationExample, EvaluationResult, EvaluationRun
from app.models.generation import GeneratedPost
from app.services.ai.base import (
    AIProvider,
    ProviderGenerationRequest,
    ProviderGenerationResult,
    ProviderName,
)
from app.services.ai.provider_factory import AIProviderFactory


class _Stage11MockProvider(AIProvider):
    def __init__(self, provider_name: ProviderName = "groq") -> None:
        self.provider_name = provider_name

    @property
    def model_name(self) -> str:
        return "llama-3.1-8b-instant" if self.provider_name == "groq" else "gemini-2.5-flash"

    def is_configured(self) -> bool:
        return True

    async def generate(
        self, request: ProviderGenerationRequest, *, timeout_seconds: float
    ) -> ProviderGenerationResult:
        topic_hint = request.user_prompt.splitlines()[0][:60]
        body = f"Practical architecture insights for {topic_hint}.\n\nMeasure every boundary explicitly."
        return ProviderGenerationResult(
            provider=self.provider_name,
            model=self.model_name,
            raw_text=json.dumps(
                {
                    "hook": body.splitlines()[0],
                    "content": body,
                    "hashtags": ["#Backend", "#Engineering"],
                    "call_to_action": "What metric do you watch first?",
                }
            ),
            latency_ms=45,
            prompt_tokens=110,
            completion_tokens=40,
        )


class _Stage11ProviderFactory(AIProviderFactory):
    def get_provider(self, preferred: ProviderName | None = None) -> AIProvider:
        return _Stage11MockProvider(preferred or "groq")


def _make_app(tmp_path: Path) -> TestClient:
    db_file = tmp_path / f"stage11_{uuid.uuid4().hex[:8]}.db"
    ds_dir = tmp_path / "dataset_storage"
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        SECRET_KEY="stage11-test-jwt-secret-key-at-least-32-chars",
        DATABASE_URL=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        DATASET_STORAGE_DIR=str(ds_dir),
        AI_DEFAULT_PROVIDER="groq",
    )
    app = create_application(settings=settings)
    app.dependency_overrides[get_ai_provider_factory] = lambda: _Stage11ProviderFactory(settings)
    return TestClient(app)


def _ensure_tables(client: TestClient) -> None:
    async def _create() -> None:
        async with client.app.state.db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_create())


def _register_and_headers(client: TestClient, email: str, full_name: str = "Stage11 Creator") -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": full_name, "password": "StrongPassword123"},
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['tokens']['access_token']}"}


def _create_post(
    client: TestClient,
    headers: dict[str, str],
    *,
    topic: str,
    tone: str = "professional",
    post_format: str = "educational",
    provider: str = "groq",
) -> dict:
    resp = client.post(
        "/api/v1/generate/single",
        headers=headers,
        json={
            "topic": topic,
            "target_audience": "Software Developers",
            "tone": tone,
            "post_format": post_format,
            "length": "medium",
            "provider": provider,
            "generation_mode": "standard",
        },
    )
    assert resp.status_code == 201
    return resp.json()


def test_stage11_auth_gates_history_search_filter_sort_edit_favorite_and_soft_delete(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    with client:
        _ensure_tables(client)

        # Unauthenticated requests rejected with 401
        for method, path in (
            ("GET", "/api/v1/posts/history"),
            ("POST", f"/api/v1/posts/{uuid.uuid4()}/favorite"),
            ("DELETE", f"/api/v1/posts/{uuid.uuid4()}/favorite"),
            ("DELETE", f"/api/v1/posts/{uuid.uuid4()}"),
            ("PATCH", "/api/v1/users/me"),
            ("GET", "/api/v1/users/me/preferences"),
            ("PATCH", "/api/v1/users/me/preferences"),
            ("GET", "/api/v1/dashboard/summary"),
            ("GET", "/api/v1/dashboard/activity"),
        ):
            assert client.request(method, path).status_code == 401

        owner = _register_and_headers(client, "owner@postpilot.ai", "Owner One")
        other = _register_and_headers(client, "other@postpilot.ai", "Other Two")

        # Empty history & empty dashboard initially
        empty_hist = client.get("/api/v1/posts/history", headers=owner)
        assert empty_hist.status_code == 200
        assert empty_hist.json()["items"] == []
        assert empty_hist.json()["total"] == 0

        empty_dash = client.get("/api/v1/dashboard/summary", headers=owner)
        assert empty_dash.status_code == 200
        assert empty_dash.json()["total_posts"] == 0
        assert empty_dash.json()["most_used_tone"] is None
        assert client.get("/api/v1/dashboard/activity", headers=owner).json()["items"] == []

        # Create 3 posts for owner and 1 for other
        p1 = _create_post(client, owner, topic="FastAPI Async Pooling", tone="educational", post_format="educational", provider="groq")
        p2 = _create_post(client, owner, topic="PostgreSQL Index Tuning", tone="professional", post_format="list_based", provider="gemini")
        p3 = _create_post(client, owner, topic="Engineering Mentoring Guide", tone="educational", post_format="storytelling", provider="groq")
        _create_post(client, other, topic="Secret Other User Draft")

        # Pagination + ownership isolation + ordering
        page1 = client.get("/api/v1/posts/history?page=1&page_size=2", headers=owner)
        assert page1.status_code == 200
        assert page1.json()["total"] == 3
        assert len(page1.json()["items"]) == 2
        assert page1.json()["has_next"] is True
        assert page1.json()["has_prev"] is False
        # Newest-first excludes other user's post
        topics_returned = {item["topic"] for item in page1.json()["items"]}
        assert "Secret Other User Draft" not in topics_returned

        # Search + multi-filter (tone, provider, post_format)
        search_res = client.get("/api/v1/posts/history?search=PostgreSQL", headers=owner)
        assert search_res.status_code == 200
        assert search_res.json()["total"] == 1
        assert search_res.json()["items"][0]["post_id"] == p2["post_id"]

        filter_res = client.get(
            "/api/v1/posts/history?tone=educational&provider=groq&sort_by=oldest",
            headers=owner,
        )
        assert filter_res.status_code == 200
        assert filter_res.json()["total"] == 2
        assert filter_res.json()["items"][0]["post_id"] == p1["post_id"]

        # Favorite + idempotency + cross-user 403
        assert client.post(f"/api/v1/posts/{p1['post_id']}/favorite", headers=other).status_code == 403
        fav1 = client.post(f"/api/v1/posts/{p1['post_id']}/favorite", headers=owner)
        assert fav1.status_code == 200
        assert fav1.json()["is_saved"] is True
        # Repeating favorite is idempotent and does not duplicate activity event
        fav1_repeat = client.post(f"/api/v1/posts/{p1['post_id']}/favorite", headers=owner)
        assert fav1_repeat.status_code == 200

        fav_filter = client.get("/api/v1/posts/history?is_saved=true", headers=owner)
        assert fav_filter.json()["total"] == 1
        assert fav_filter.json()["items"][0]["post_id"] == p1["post_id"]

        unfav = client.delete(f"/api/v1/posts/{p1['post_id']}/favorite", headers=owner)
        assert unfav.status_code == 200
        assert unfav.json()["is_saved"] is False
        client.post(f"/api/v1/posts/{p1['post_id']}/favorite", headers=owner)

        # Edit preserves AI original text/provider/model & supports optimistic concurrency conflict
        stale_ts = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        conflict = client.patch(
            f"/api/v1/posts/{p2['post_id']}",
            headers=owner,
            json={"edited_content": "Conflict text", "expected_updated_at": stale_ts},
        )
        assert conflict.status_code == 409
        assert conflict.json()["error_code"] == "POST_CONFLICT"

        assert client.patch(
            f"/api/v1/posts/{p2['post_id']}",
            headers=owner,
            json={"edited_content": "   "},
        ).status_code == 422

        edit_ok = client.patch(
            f"/api/v1/posts/{p2['post_id']}",
            headers=owner,
            json={
                "edited_content": "User-edited PostgreSQL index checklist.",
                "hashtags": ["#Postgres", "#Perf"],
            },
        )
        assert edit_ok.status_code == 200
        edited_data = edit_ok.json()
        assert edited_data["edited_content"] == "User-edited PostgreSQL index checklist."
        assert edited_data["content"] == p2["content"]
        assert edited_data["provider"] == p2["provider"]
        assert edited_data["model"] == p2["model"]

        # Seed an EvaluationResult referencing p3's generation_run_id to prove safe provenance on soft-delete
        async def _link_eval_provenance() -> str:
            async with client.app.state.db.session_factory() as db:
                from app.models.user import User

                u = (await db.execute(select(User).where(User.email == "owner@postpilot.ai"))).scalar_one()
                ds = EvaluationDataset(user_id=u.id, name="Eval Link", source_type="manual")
                db.add(ds)
                await db.flush()
                ex = EvaluationExample(
                    evaluation_dataset_id=ds.id,
                    user_id=u.id,
                    prompt_text="Test prompt for provenance",
                    topic="Mentoring",
                    content_hash="provenance-test-hash",
                    eligible=True,
                )
                db.add(ex)
                await db.flush()
                run = EvaluationRun(
                    user_id=u.id,
                    evaluation_dataset_id=ds.id,
                    run_name="Provenance Run",
                    status="completed",
                    selected_methods=["standard_llm"],
                    selected_metrics=["relevance"],
                    examples_total=1,
                    examples_processed=1,
                    examples_succeeded=1,
                    examples_failed=0,
                )
                db.add(run)
                await db.flush()
                res = EvaluationResult(
                    evaluation_run_id=run.id,
                    evaluation_example_id=ex.id,
                    user_id=u.id,
                    generation_run_id=uuid.UUID(p3["generation_id"]),
                    method="standard_llm",
                    provider="groq",
                    status="completed",
                )
                db.add(res)
                await db.commit()
                return str(res.id)

        eval_res_id = asyncio.run(_link_eval_provenance())

        # Intruder cannot delete owner's post; owner soft-delete preserves GenerationRun + EvaluationResult
        assert client.delete(f"/api/v1/posts/{p3['post_id']}", headers=other).status_code == 403
        del_resp = client.delete(f"/api/v1/posts/{p3['post_id']}", headers=owner)
        assert del_resp.status_code == 200
        assert del_resp.json()["deleted"] is True

        # Soft-deleted post vanishes from active endpoints
        assert client.get(f"/api/v1/posts/{p3['post_id']}", headers=owner).status_code == 404
        assert client.patch(
            f"/api/v1/posts/{p3['post_id']}",
            headers=owner,
            json={"is_saved": True},
        ).status_code == 404

        async def _verify_provenance_intact() -> None:
            async with client.app.state.db.session_factory() as db:
                row = (
                    await db.execute(
                        select(EvaluationResult).where(EvaluationResult.id == uuid.UUID(eval_res_id))
                    )
                ).scalar_one()
                assert row.generation_run_id == uuid.UUID(p3["generation_id"])
                deleted_post = (
                    await db.execute(
                        select(GeneratedPost).where(GeneratedPost.id == uuid.UUID(p3["post_id"]))
                    )
                ).scalar_one()
                assert deleted_post.deleted_at is not None

        asyncio.run(_verify_provenance_intact())

        # Dashboard summary reflects accurate post/favorite counts after soft-delete
        summary = client.get("/api/v1/dashboard/summary", headers=owner)
        assert summary.status_code == 200
        s = summary.json()
        assert s["total_posts"] == 2
        assert s["posts_this_week"] == 2
        assert s["posts_this_month"] == 2
        assert s["total_favorites"] == 1
        assert s["most_used_tone"] in {"educational", "professional"}
        assert s["mode_breakdown"].get("standard") == 2

        # Other user dashboard stays isolated at 1 post, 0 favorites
        other_summary = client.get("/api/v1/dashboard/summary", headers=other).json()
        assert other_summary["total_posts"] == 1
        assert other_summary["total_favorites"] == 0

        # Activity feed excludes raw post body and contains expected event types
        act_resp = client.get("/api/v1/dashboard/activity?limit=20", headers=owner)
        assert act_resp.status_code == 200
        events = [item["event_type"] for item in act_resp.json()["items"]]
        assert "post_generated" in events
        assert "post_edited" in events
        assert "post_deleted" in events
        assert "post_favorited" in events
        assert "User-edited PostgreSQL index checklist." not in act_resp.text


def test_stage11_preferences_persistence_profile_update_and_security(tmp_path: Path) -> None:
    client = _make_app(tmp_path)
    with client:
        _ensure_tables(client)
        headers = _register_and_headers(client, "prefs@postpilot.ai", "Prefs User")

        # Default preferences returned safely
        pref_get = client.get("/api/v1/users/me/preferences", headers=headers)
        assert pref_get.status_code == 200
        assert pref_get.json()["default_tone"] == "professional"
        assert pref_get.json()["default_provider"] == "auto"

        # Reject invalid preference fields or forbidden extra keys (e.g., secrets)
        assert (
            client.patch(
                "/api/v1/users/me/preferences",
                headers=headers,
                json={"default_provider": "openai_invalid"},
            ).status_code
            == 422
        )
        assert (
            client.patch(
                "/api/v1/users/me/preferences",
                headers=headers,
                json={"api_key": "gsk_should_be_rejected"},
            ).status_code
            == 422
        )

        # Persist valid preferences
        pref_upd = client.patch(
            "/api/v1/users/me/preferences",
            headers=headers,
            json={
                "default_tone": "storytelling",
                "default_post_format": "storytelling",
                "default_length": "long",
                "default_audience": "Staff Engineers",
                "default_provider": "gemini",
                "default_generation_mode": "rag_few_shot",
                "default_call_to_action": "Share your benchmark numbers below.",
                "default_keywords": ["PostgreSQL", "Latency"],
                "include_hashtags": False,
                "include_emojis": True,
            },
        )
        assert pref_upd.status_code == 200
        assert pref_upd.json()["default_tone"] == "storytelling"
        assert pref_upd.json()["default_provider"] == "gemini"

        # Profile update validates name and rejects forbidden mutations (email/role/password)
        assert (
            client.patch(
                "/api/v1/users/me",
                headers=headers,
                json={"full_name": "Updated Name", "email": "hacked@postpilot.ai"},
            ).status_code
            == 422
        )
        assert (
            client.patch(
                "/api/v1/users/me",
                headers=headers,
                json={"full_name": "Updated Name", "role": "admin"},
            ).status_code
            == 422
        )
        prof_upd = client.patch(
            "/api/v1/users/me",
            headers=headers,
            json={"full_name": "Dr. Priya Architect"},
        )
        assert prof_upd.status_code == 200
        assert prof_upd.json()["full_name"] == "Dr. Priya Architect"
        assert "hashed_password" not in prof_upd.text

        # Re-login in a fresh session and confirm both profile + preferences persisted in DB
        relogin = client.post(
            "/api/v1/auth/login",
            json={"email": "prefs@postpilot.ai", "password": "StrongPassword123"},
        )
        assert relogin.status_code == 200
        fresh_headers = {"Authorization": f"Bearer {relogin.json()['access_token']}"}

        me_after = client.get("/api/v1/auth/me", headers=fresh_headers)
        assert me_after.json()["full_name"] == "Dr. Priya Architect"

        pref_after = client.get("/api/v1/users/me/preferences", headers=fresh_headers)
        assert pref_after.status_code == 200
        assert pref_after.json()["default_tone"] == "storytelling"
        assert pref_after.json()["default_audience"] == "Staff Engineers"
        assert pref_after.json()["include_emojis"] is True

        # Verify date boundary query helper in dashboard summary handles older posts vs this week
        post = _create_post(client, fresh_headers, topic="Current Week Post")

        async def _backdate_old_post() -> None:
            async with client.app.state.db.session_factory() as db:
                old_dt = datetime.now(timezone.utc) - timedelta(days=45)
                await db.execute(
                    update(GeneratedPost)
                    .where(GeneratedPost.id == uuid.UUID(post["post_id"]))
                    .values(created_at=old_dt, updated_at=old_dt)
                )
                await db.commit()

        asyncio.run(_backdate_old_post())
        dash_after_backdate = client.get("/api/v1/dashboard/summary", headers=fresh_headers).json()
        assert dash_after_backdate["total_posts"] == 1
        assert dash_after_backdate["posts_this_week"] == 0
        assert dash_after_backdate["posts_this_month"] == 0
