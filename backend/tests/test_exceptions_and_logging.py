"""Tests for global exception handling and structured logging."""

from __future__ import annotations

import json
import logging

from fastapi.testclient import TestClient
from pydantic import BaseModel, field_validator

from app.core.config import Settings
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    ExternalServiceError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    UnauthorizedError,
)
from app.core.logging import configure_logging, get_logger, request_id_ctx
from app.main import create_application


def test_unknown_route_returns_standard_error_envelope(client: TestClient) -> None:
    """Standard Starlette 404 responses use the unified detail + error_code envelope."""
    response = client.get("/api/v1/nonexistent-endpoint")
    assert response.status_code == 404
    payload = response.json()
    assert payload["error_code"] == "HTTP_404"
    assert "detail" in payload


def test_custom_app_exceptions_and_validation_and_unhandled_errors() -> None:
    """Custom exceptions, validation errors, and 500 errors render consistently."""
    settings = Settings(_env_file=None, APP_ENV="test")
    app = create_application(settings=settings)

    class SamplePayload(BaseModel):
        count: int

        @field_validator("count")
        @classmethod
        def must_be_positive(cls, value: int) -> int:
            if value <= 0:
                raise ValueError("count must be positive")
            return value

    @app.get("/_test/not-found")
    async def raise_not_found() -> None:
        raise NotFoundError("Persona was not found.", error_code="PERSONA_NOT_FOUND")

    @app.get("/_test/conflict")
    async def raise_conflict() -> None:
        raise ConflictError("Duplicate name.")

    @app.get("/_test/bad-request")
    async def raise_bad_request() -> None:
        raise BadRequestError("Invalid input.")

    @app.get("/_test/unauthorized")
    async def raise_unauthorized() -> None:
        raise UnauthorizedError()

    @app.get("/_test/forbidden")
    async def raise_forbidden() -> None:
        raise ForbiddenError()

    @app.get("/_test/external")
    async def raise_external() -> None:
        raise ExternalServiceError("Groq timeout.")

    @app.get("/_test/unavailable")
    async def raise_unavailable() -> None:
        raise ServiceUnavailableError("FAISS not loaded.")

    @app.post("/_test/validate")
    async def validate_body(body: SamplePayload) -> dict[str, int]:
        return {"count": body.count}

    @app.get("/_test/crash")
    async def raise_unhandled() -> None:
        raise RuntimeError("sensitive internal trace detail")

    with TestClient(app, raise_server_exceptions=False) as local_client:
        cases = [
            ("/_test/not-found", 404, "PERSONA_NOT_FOUND"),
            ("/_test/conflict", 409, "RESOURCE_CONFLICT"),
            ("/_test/bad-request", 400, "BAD_REQUEST"),
            ("/_test/unauthorized", 401, "UNAUTHORIZED"),
            ("/_test/forbidden", 403, "FORBIDDEN"),
            ("/_test/external", 502, "EXTERNAL_SERVICE_ERROR"),
            ("/_test/unavailable", 503, "SERVICE_UNAVAILABLE"),
        ]
        for path, expected_status, expected_code in cases:
            resp = local_client.get(path)
            assert resp.status_code == expected_status
            data = resp.json()
            assert data["error_code"] == expected_code
            assert isinstance(data["detail"], str)

        val_resp = local_client.post("/_test/validate", json={"count": -1})
        assert val_resp.status_code == 422
        val_data = val_resp.json()
        assert val_data["error_code"] == "VALIDATION_ERROR"
        assert len(val_data["errors"]) == 1

        crash_resp = local_client.get("/_test/crash")
        assert crash_resp.status_code == 500
        crash_data = crash_resp.json()
        assert crash_data["error_code"] == "INTERNAL_SERVER_ERROR"
        assert "sensitive internal trace detail" not in crash_data["detail"]


def test_json_logging_includes_request_id(capsys) -> None:
    """JSON logging formatter emits valid JSON including the ContextVar request_id."""
    configure_logging(level="INFO", log_json=True)
    logger = get_logger("tests.logging")
    token = request_id_ctx.set("req-json-999")
    try:
        logger.info("Structured log test message")
    finally:
        request_id_ctx.reset(token)
        configure_logging(level="INFO", log_json=False)

    captured = capsys.readouterr().out.strip().splitlines()
    record = json.loads(captured[-1])
    assert record["level"] == "INFO"
    assert record["request_id"] == "req-json-999"
    assert record["message"] == "Structured log test message"
    assert logging.getLogger("tests.logging").name == "tests.logging"
