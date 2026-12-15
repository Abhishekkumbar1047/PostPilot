"""API tests for root, health check, model status, OpenAPI docs, and CORS."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_application


def test_root_endpoint(client: TestClient) -> None:
    """Root endpoint returns service metadata and API navigation links."""
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["service"] == "PostPilot AI"
    assert payload["api_v1_prefix"] == "/api/v1"
    assert payload["health"] == "/api/v1/health"
    assert payload["docs"] == "/docs"


def test_health_endpoint_and_headers(client: TestClient) -> None:
    """Health endpoint returns expected schema and request-tracking headers."""
    response = client.get("/api/v1/health", headers={"X-Request-ID": "req-test-123"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req-test-123"
    assert "X-Process-Time-Ms" in response.headers

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["app_name"] == "PostPilot AI"
    assert payload["environment"] == "test"
    assert payload["database"] == "disconnected"
    assert payload["faiss_index_loaded"] is False
    assert payload["faiss_vector_count"] == 0
    assert payload["local_lora_loaded"] is False
    assert payload["local_base_model"] == "meta-llama/Llama-3.2-3B-Instruct"
    assert payload["groq_configured"] is False
    assert payload["gemini_configured"] is False
    assert "timestamp" in payload


def test_models_status_endpoint_when_unconfigured(client: TestClient) -> None:
    """Models status reports all 3 generation backends and artifact existence."""
    response = client.get("/api/v1/models/status")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "partial"
    assert set(payload["backends"].keys()) == {"rag_groq", "rag_gemini", "local_lora"}
    assert payload["backends"]["rag_groq"]["available"] is False
    assert payload["backends"]["rag_gemini"]["available"] is False
    assert payload["backends"]["local_lora"]["available"] is False


def test_models_status_with_artifacts_and_keys(tmp_path: Path) -> None:
    """Models status marks backends available when keys and artifact files exist."""
    faiss_file = tmp_path / "posts.index"
    faiss_file.write_bytes(b"mock-faiss-bytes")

    lora_dir = tmp_path / "lora-v1"
    lora_dir.mkdir()
    (lora_dir / "adapter_config.json").write_text("{}", encoding="utf-8")

    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        GROQ_API_KEY="gsk_test_key",
        GEMINI_API_KEY="AIza_test_key",
        FAISS_INDEX_PATH=str(faiss_file),
        LORA_ADAPTER_PATH=str(lora_dir),
    )
    app = create_application(settings=settings)
    with TestClient(app) as local_client:
        response = local_client.get("/api/v1/models/status")
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ok"
        assert payload["faiss_index_exists"] is True
        assert payload["lora_adapter_exists"] is True
        assert payload["backends"]["rag_groq"]["available"] is True
        assert payload["backends"]["rag_gemini"]["available"] is True
        assert payload["backends"]["local_lora"]["available"] is True


def test_openapi_and_docs_endpoints(client: TestClient) -> None:
    """OpenAPI schema, Swagger UI, and ReDoc endpoints are served cleanly."""
    openapi_resp = client.get("/api/v1/openapi.json")
    assert openapi_resp.status_code == 200
    schema = openapi_resp.json()
    assert "/api/v1/health" in schema["paths"]
    assert "/api/v1/models/status" in schema["paths"]

    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200

    redoc_resp = client.get("/redoc")
    assert redoc_resp.status_code == 200


def test_cors_preflight_headers(client: TestClient) -> None:
    """CORS preflight requests for configured origins return allow-origin headers."""
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
