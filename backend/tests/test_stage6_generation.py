"""Stage 6 tests for Groq & Gemini providers, prompt builder, fallback, persistence & safety."""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import groq
import httpx
import pytest
from fastapi.testclient import TestClient
from google.genai import errors as genai_errors

from app.api.v1.endpoints.generation import get_ai_provider_factory
from app.core.config import Settings
from app.core.exceptions import BadRequestError
from app.db.base import Base
from app.main import create_application
from app.services.ai.base import (
    AIProvider,
    AIProviderAuthError,
    AIProviderConfigError,
    AIProviderError,
    AIProviderRateLimitError,
    AIProviderTimeoutError,
    ProviderGenerationRequest,
    ProviderGenerationResult,
    ProviderName,
)
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.generation_service import parse_generated_output
from app.services.ai.groq_provider import GroqProvider
from app.services.ai.prompt_builder import PromptBuilder
from app.services.ai.provider_factory import AIProviderFactory


def _fake_httpx_response(status_code: int = 400) -> httpx.Response:
    req = httpx.Request("POST", "https://api.example.invalid/v1/chat/completions")
    return httpx.Response(status_code=status_code, request=req)


def _sample_provider_request() -> ProviderGenerationRequest:
    return ProviderGenerationRequest(
        system_instruction="Write a structured LinkedIn post.",
        user_prompt="Topic: FastAPI database pooling.",
        temperature=0.7,
        max_tokens=450,
    )


class _StubProvider(AIProvider):
    def __init__(
        self,
        name: ProviderName,
        *,
        configured: bool = True,
        model: str = "stub-model",
        outcomes: list[Any] | None = None,
    ) -> None:
        self.provider_name = name
        self._configured = configured
        self._model = model
        self._outcomes = list(outcomes or [])
        self.calls = 0

    @property
    def model_name(self) -> str:
        return self._model

    def is_configured(self) -> bool:
        return self._configured

    async def generate(
        self,
        request: ProviderGenerationRequest,
        *,
        timeout_seconds: float,
    ) -> ProviderGenerationResult:
        self.calls += 1
        outcome = self._outcomes.pop(0) if self._outcomes else ProviderGenerationResult(
            raw_text=json.dumps(
                {
                    "hook": "Strong opening line.",
                    "content": "Async connection pooling keeps tail latencies stable under bursts.",
                    "hashtags": ["#FastAPI", "#PostgreSQL"],
                    "call_to_action": "How do you tune your pools?",
                }
            ),
            provider=self.provider_name,
            model=self._model,
            prompt_tokens=120,
            completion_tokens=85,
            latency_ms=42,
        )
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class _StubFactory(AIProviderFactory):
    def __init__(self, settings: Settings, providers: dict[str, AIProvider]) -> None:
        super().__init__(settings)
        self._providers = providers

    def get_provider(self, name: ProviderName | str) -> AIProvider:
        key = name.strip().lower()
        if key not in self._providers:
            raise BadRequestError(
                f"Unsupported AI provider '{name}'.",
                error_code="UNSUPPORTED_AI_PROVIDER",
            )
        return self._providers[key]


def _setup_app(
    tmp_path: Path,
    providers: dict[str, AIProvider] | None = None,
    **setting_overrides: Any,
) -> tuple[TestClient, Settings]:
    db_file = tmp_path / f"stage6_{uuid.uuid4().hex[:8]}.db"
    defaults: dict[str, Any] = {
        "_env_file": None,
        "APP_ENV": "test",
        "SECRET_KEY": "stage6-test-jwt-secret-key-at-least-32-chars",
        "DATABASE_URL": f"sqlite+aiosqlite:///{db_file.as_posix()}",
        "GROQ_API_KEY": "gsk_test_mock_key_never_used_live",
        "GEMINI_API_KEY": "AIzaTestMockKeyNeverUsedLive",
        "AI_DEFAULT_PROVIDER": "groq",
        "AI_FALLBACK_ENABLED": False,
        "AI_MAX_RETRIES": 1,
    }
    defaults.update(setting_overrides)
    settings = Settings(**defaults)
    app = create_application(settings=settings)
    if providers is not None:
        app.dependency_overrides[get_ai_provider_factory] = lambda: _StubFactory(
            settings, providers
        )
    client = TestClient(app)
    return client, settings


def _ensure_tables(client: TestClient) -> None:
    async def _init_tables() -> None:
        async with client.app.state.db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_init_tables())


def _register_and_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Stage Six Author",
            "password": "StrongPassword123",
        },
    )
    assert resp.status_code == 201
    token = resp.json()["tokens"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# 1. PromptBuilder & output parsing tests
# ---------------------------------------------------------------------------


def test_prompt_builder_and_output_parsing() -> None:
    settings = Settings(_env_file=None, AI_SHORT_MAX_TOKENS=320)
    builder = PromptBuilder(settings)
    built = builder.build(
        topic="Connection pooling in FastAPI",
        description="Focus on production saturation limits",
        target_audience="Software Developers",
        tone="thought_leadership",
        post_format="problem_solution",
        length="short",
        keywords=["asyncpg", "PostgreSQL"],
        call_to_action="What pool size works best for your workload?",
        include_hashtags=True,
        include_emojis=False,
    )
    assert built.max_tokens == 320
    assert "NEVER fabricate personal experiences" in built.system_instruction
    assert "Do NOT include any emojis." in built.system_instruction
    assert "thought_leadership" in built.user_prompt
    assert "asyncpg, PostgreSQL" in built.user_prompt

    fenced = '```json\n{"hook": "Watch your pools", "content": "Always cap pool overflow.", "hashtags": ["FastAPI", "#fastapi", "SQL"], "call_to_action": "Agree?"}\n```'
    parsed = parse_generated_output(fenced, include_hashtags=True, provider_name="groq")
    assert parsed.hook == "Watch your pools"
    assert parsed.content == "Always cap pool overflow."
    assert parsed.hashtags == ["#FastAPI", "#SQL"]

    no_tags = parse_generated_output(fenced, include_hashtags=False, provider_name="groq")
    assert no_tags.hashtags == []


# ---------------------------------------------------------------------------
# 2. Groq & Gemini Provider Unit Tests (Mocked SDK Clients)
# ---------------------------------------------------------------------------


async def test_groq_provider_success_and_error_mapping() -> None:
    req = _sample_provider_request()

    unconfigured = GroqProvider(Settings(_env_file=None, GROQ_API_KEY="your_groq_api_key_here"))
    with pytest.raises(AIProviderConfigError):
        await unconfigured.generate(req, timeout_seconds=5.0)

    settings = Settings(_env_file=None, GROQ_API_KEY="gsk_unit_test_secret_value")

    async def _ok_create(**_kwargs: Any) -> Any:
        return SimpleNamespace(
            model="llama-3.3-70b-versatile",
            choices=[SimpleNamespace(message=SimpleNamespace(content="Post body #Dev"), finish_reason="stop")],
            usage=SimpleNamespace(prompt_tokens=50, completion_tokens=20),
        )

    ok_provider = GroqProvider(
        settings,
        client_factory=lambda _k, _t: SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=_ok_create))
        ),
    )
    res = await ok_provider.generate(req, timeout_seconds=5.0)
    assert res.provider == "groq"
    assert res.model == "llama-3.3-70b-versatile"
    assert res.raw_text == "Post body #Dev"
    assert res.prompt_tokens == 50

    async def _empty_create(**_kwargs: Any) -> Any:
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="   "))])

    empty_provider = GroqProvider(
        settings,
        client_factory=lambda _k, _t: SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=_empty_create))
        ),
    )
    with pytest.raises(AIProviderError):
        await empty_provider.generate(req, timeout_seconds=5.0)

    async def _malformed_create(**_kwargs: Any) -> Any:
        return SimpleNamespace(choices=[])

    malformed_provider = GroqProvider(
        settings,
        client_factory=lambda _k, _t: SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=_malformed_create))
        ),
    )
    with pytest.raises(AIProviderError):
        await malformed_provider.generate(req, timeout_seconds=5.0)

    error_cases: list[tuple[Exception, type[Exception]]] = [
        (groq.AuthenticationError("bad key", response=_fake_httpx_response(401), body=None), AIProviderAuthError),
        (groq.RateLimitError("slow down", response=_fake_httpx_response(429), body=None), AIProviderRateLimitError),
        (groq.APITimeoutError(request=_fake_httpx_response().request), AIProviderTimeoutError),
        (groq.InternalServerError("down", response=_fake_httpx_response(500), body=None), AIProviderError),
    ]
    for raised, expected in error_cases:
        async def _fail_create(_err: Exception = raised, **_kwargs: Any) -> Any:
            raise _err

        err_provider = GroqProvider(
            settings,
            client_factory=lambda _k, _t, fn=_fail_create: SimpleNamespace(
                chat=SimpleNamespace(completions=SimpleNamespace(create=fn))
            ),
        )
        with pytest.raises(expected):
            await err_provider.generate(req, timeout_seconds=5.0)


async def test_gemini_provider_success_and_error_mapping() -> None:
    req = _sample_provider_request()

    unconfigured = GeminiProvider(Settings(_env_file=None, GEMINI_API_KEY=""))
    with pytest.raises(AIProviderConfigError):
        await unconfigured.generate(req, timeout_seconds=5.0)

    settings = Settings(_env_file=None, GEMINI_API_KEY="AIzaUnitTestSecretValue")

    async def _ok_generate(**_kwargs: Any) -> Any:
        return SimpleNamespace(
            text="Gemini insights post.",
            usage_metadata=SimpleNamespace(prompt_token_count=44, candidates_token_count=31),
        )

    ok_provider = GeminiProvider(
        settings,
        client_factory=lambda _k: SimpleNamespace(
            aio=SimpleNamespace(models=SimpleNamespace(generate_content=_ok_generate))
        ),
    )
    res = await ok_provider.generate(req, timeout_seconds=5.0)
    assert res.provider == "gemini"
    assert res.raw_text == "Gemini insights post."
    assert res.completion_tokens == 31

    async def _empty_generate(**_kwargs: Any) -> Any:
        return SimpleNamespace(text="")

    empty_provider = GeminiProvider(
        settings,
        client_factory=lambda _k: SimpleNamespace(
            aio=SimpleNamespace(models=SimpleNamespace(generate_content=_empty_generate))
        ),
    )
    with pytest.raises(AIProviderError):
        await empty_provider.generate(req, timeout_seconds=5.0)

    gemini_errors: list[tuple[Exception, type[Exception]]] = [
        (genai_errors.ClientError(401, {"error": {"message": "invalid"}}, None), AIProviderAuthError),
        (genai_errors.ClientError(429, {"error": {"message": "quota"}}, None), AIProviderRateLimitError),
        (genai_errors.ServerError(503, {"error": {"message": "unavailable"}}, None), AIProviderError),
        (asyncio.TimeoutError(), AIProviderTimeoutError),
    ]
    for raised, expected in gemini_errors:
        async def _fail_gen(_err: Exception = raised, **_kwargs: Any) -> Any:
            raise _err

        err_provider = GeminiProvider(
            settings,
            client_factory=lambda _k, fn=_fail_gen: SimpleNamespace(
                aio=SimpleNamespace(models=SimpleNamespace(generate_content=fn))
            ),
        )
        with pytest.raises(expected):
            await err_provider.generate(req, timeout_seconds=5.0)


# ---------------------------------------------------------------------------
# 3. API Endpoints, Fallback Policy, Persistence & Ownership Isolation
# ---------------------------------------------------------------------------


def test_generation_endpoint_auth_validation_and_crud(tmp_path: Path) -> None:
    groq_stub = _StubProvider("groq", model="llama-3.1-8b-instant")
    gemini_stub = _StubProvider("gemini", model="gemini-2.0-flash")
    client, settings = _setup_app(
        tmp_path, providers={"groq": groq_stub, "gemini": gemini_stub}
    )

    with client:
        _ensure_tables(client)
        # Unauthenticated requests fail
        assert client.post("/api/v1/generate/single", json={"topic": "Testing"}).status_code == 401

        user_a_headers = _register_and_headers(client, "author_a@postpilot.ai")
        user_b_headers = _register_and_headers(client, "author_b@postpilot.ai")

        # Invalid payload triggers 422
        bad = client.post(
            "/api/v1/generate/single",
            headers=user_a_headers,
            json={"topic": "ab", "tone": "unsupported_tone"},
        )
        assert bad.status_code == 422
        assert bad.json()["error_code"] == "VALIDATION_ERROR"

        # Default generation uses Groq
        gen_resp = client.post(
            "/api/v1/generate/single",
            headers=user_a_headers,
            json={
                "topic": "PostgreSQL Indexing Basics",
                "description": "Why composite indexes speed up filtered reads.",
                "target_audience": "Software Developers",
                "tone": "educational",
                "post_format": "problem_solution",
                "length": "medium",
                "keywords": ["PostgreSQL", "B-Tree"],
                "call_to_action": "Which index pitfall bit you first?",
            },
        )
        assert gen_resp.status_code == 201
        body = gen_resp.json()
        assert body["provider"] == "groq"
        assert body["model"] == "llama-3.1-8b-instant"
        assert body["is_saved"] is False
        assert settings.GROQ_API_KEY not in gen_resp.text
        assert settings.GEMINI_API_KEY not in gen_resp.text

        post_id = body["post_id"]
        gen_id = body["generation_id"]

        # Explicit provider selection routes directly to Gemini
        gem_resp = client.post(
            "/api/v1/generate/single",
            headers=user_a_headers,
            json={
                "topic": "Gemini Editorial Check",
                "target_audience": "Founders",
                "tone": "conversational",
                "post_format": "standard",
                "length": "short",
                "provider": "gemini",
            },
        )
        assert gem_resp.status_code == 201
        assert gem_resp.json()["provider"] == "gemini"
        assert gemini_stub.calls == 1

        # Edit and save owned post
        patch_resp = client.patch(
            f"/api/v1/posts/{post_id}",
            headers=user_a_headers,
            json={
                "edited_content": "Edited production takeaway about composite indexes.",
                "hashtags": ["PostgreSQL", "Performance"],
                "is_saved": True,
            },
        )
        assert patch_resp.status_code == 200
        patched = patch_resp.json()
        assert patched["is_saved"] is True
        assert patched["edited_content"] == "Edited production takeaway about composite indexes."
        assert patched["hashtags"] == ["#PostgreSQL", "#Performance"]

        # Owner can read updated post
        get_resp = client.get(f"/api/v1/posts/{post_id}", headers=user_a_headers)
        assert get_resp.status_code == 200
        assert get_resp.json()["is_saved"] is True

        # Owner can regenerate from owned generation_id
        regen_resp = client.post(
            f"/api/v1/generate/{gen_id}/regenerate",
            headers=user_a_headers,
            json={},
        )
        assert regen_resp.status_code == 201
        assert regen_resp.json()["generation_id"] != gen_id

        # Another user (User B) cannot read, edit, or regenerate User A's content
        assert client.get(f"/api/v1/posts/{post_id}", headers=user_b_headers).status_code == 403
        assert (
            client.patch(
                f"/api/v1/posts/{post_id}",
                headers=user_b_headers,
                json={"is_saved": False},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/generate/{gen_id}/regenerate",
                headers=user_b_headers,
                json={},
            ).status_code
            == 403
        )


def test_fallback_policy_enabled_vs_disabled_and_explicit_choice(tmp_path: Path) -> None:
    # 1. Fallback enabled succeeds via Gemini when default Groq fails with retryable error
    groq_down = _StubProvider(
        "groq",
        outcomes=[
            AIProviderRateLimitError("groq"),
            AIProviderRateLimitError("groq"),
        ],
    )
    gemini_ok = _StubProvider("gemini", model="gemini-2.0-flash")
    client, _ = _setup_app(
        tmp_path,
        providers={"groq": groq_down, "gemini": gemini_ok},
        AI_FALLBACK_ENABLED=True,
        AI_MAX_RETRIES=1,
    )
    with client:
        _ensure_tables(client)
        headers = _register_and_headers(client, "fallback_on@postpilot.ai")
        resp = client.post(
            "/api/v1/generate/single",
            headers=headers,
            json={"topic": "Resilient API Architecture"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["provider"] == "gemini"
        assert data["generation_metadata"]["fallback_used"] is True
        assert groq_down.calls == 2
        assert gemini_ok.calls == 1

        # 2. Explicit provider choice MUST NOT silently fall back even when AI_FALLBACK_ENABLED=True
        groq_down._outcomes = [AIProviderTimeoutError("groq"), AIProviderTimeoutError("groq")]
        explicit_fail = client.post(
            "/api/v1/generate/single",
            headers=headers,
            json={"topic": "Strict Provider Choice", "provider": "groq"},
        )
        assert explicit_fail.status_code == 504
        assert explicit_fail.json()["error_code"] == "AI_PROVIDER_TIMEOUT"
        assert gemini_ok.calls == 1  # untouched

    # 3. Fallback disabled surfaces primary error without invoking alternative
    groq_auth_err = _StubProvider("groq", outcomes=[AIProviderAuthError("groq")])
    gemini_unused = _StubProvider("gemini")
    client_no_fb, settings_fb = _setup_app(
        tmp_path,
        providers={"groq": groq_auth_err, "gemini": gemini_unused},
        AI_FALLBACK_ENABLED=False,
        AI_MAX_RETRIES=2,
    )
    with client_no_fb:
        _ensure_tables(client_no_fb)
        headers = _register_and_headers(client_no_fb, "fallback_off@postpilot.ai")
        fail_resp = client_no_fb.post(
            "/api/v1/generate/single",
            headers=headers,
            json={"topic": "Auth Failure No Retry"},
        )
        assert fail_resp.status_code == 502
        assert fail_resp.json()["error_code"] == "AI_PROVIDER_AUTH_ERROR"
        assert groq_auth_err.calls == 1  # Auth error never retried
        assert gemini_unused.calls == 0
        assert settings_fb.GROQ_API_KEY not in fail_resp.text


def test_application_generation_rate_limit_safeguard(tmp_path: Path) -> None:
    client, _ = _setup_app(
        tmp_path,
        providers={"groq": _StubProvider("groq"), "gemini": _StubProvider("gemini")},
        AI_GENERATION_MAX_CALLS_PER_MINUTE=2,
    )
    with client:
        _ensure_tables(client)
        headers = _register_and_headers(client, "ratelimit@postpilot.ai")
        for _ in range(2):
            ok = client.post(
                "/api/v1/generate/single",
                headers=headers,
                json={"topic": "Application Budget Test"},
            )
            assert ok.status_code == 201

        blocked = client.post(
            "/api/v1/generate/single",
            headers=headers,
            json={"topic": "Exceeded Budget"},
        )
        assert blocked.status_code == 429
        assert blocked.json()["error_code"] == "AI_RATE_LIMIT_EXCEEDED"
