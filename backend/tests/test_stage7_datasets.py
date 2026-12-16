"""Stage 7 tests for CSV/JSON parsing, cleaning, dedup, normalization, metadata & APIs."""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import Settings
from app.db.base import Base
from app.main import create_application
from app.models.dataset import Dataset, DatasetRecord
from app.services.datasets.base import (
    DatasetPayloadTooLargeError,
    DatasetValidationError,
    ParsedRawRecord,
)
from app.services.datasets.cleaning import clean_record
from app.services.datasets.csv_processor import parse_csv_bytes
from app.services.datasets.dataset_service import run_processing_pipeline
from app.services.datasets.deduplication import deduplicate_records
from app.services.datasets.json_processor import parse_json_bytes
from app.services.datasets.normalization import normalize_record


def _make_dataset_app(tmp_path: Path, **overrides: Any) -> tuple[TestClient, Settings, Path]:
    db_file = tmp_path / f"stage7_{uuid.uuid4().hex[:8]}.db"
    storage_dir = tmp_path / "dataset_storage"
    defaults: dict[str, Any] = {
        "_env_file": None,
        "APP_ENV": "test",
        "SECRET_KEY": "stage7-test-jwt-secret-key-at-least-32-chars",
        "DATABASE_URL": f"sqlite+aiosqlite:///{db_file.as_posix()}",
        "DATASET_STORAGE_DIR": str(storage_dir),
        "DATASET_MAX_UPLOAD_BYTES": 1024 * 1024,
        "DATASET_MAX_RECORDS": 1000,
        "DATASET_BATCH_SIZE": 2,
    }
    defaults.update(overrides)
    settings = Settings(**defaults)
    app = create_application(settings=settings)
    client = TestClient(app)
    return client, settings, storage_dir


def _ensure_tables(client: TestClient) -> None:
    async def _create() -> None:
        async with client.app.state.db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_create())


def _register_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Dataset Owner",
            "password": "StrongPassword123",
        },
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['tokens']['access_token']}"}


# ---------------------------------------------------------------------------
# 1. Unit Tests: CSV & JSON Parsing, Cleaning, Dedup, Normalization & Metadata
# ---------------------------------------------------------------------------


def test_csv_and_json_parsers_handle_bom_quoted_values_and_errors() -> None:
    csv_bom = (
        "\ufeffpost_content,topic_category,tags\r\n"
        '"Line 1, with comma\r\nLine 2 🚀",Engineering,"FastAPI, #Python"\r\n'
    ).encode("utf-8")
    parsed_csv = parse_csv_bytes(csv_bom, max_records=10)
    assert parsed_csv.available_columns == ["post_content", "topic_category", "tags"]
    assert len(parsed_csv.records) == 1
    assert "Line 1, with comma" in str(parsed_csv.records[0].raw_fields["post_content"])

    json_wrapped = json.dumps(
        {
            "records": [
                {"text": "First insight post.", "topic": "Architecture"},
                "not-an-object",
            ]
        }
    ).encode("utf-8")
    parsed_json = parse_json_bytes(json_wrapped, max_records=10)
    assert len(parsed_json.records) == 2
    assert "__invalid_record__" in parsed_json.records[1].raw_fields

    # Error cases
    with pytest.raises(DatasetValidationError):
        parse_csv_bytes(b"", max_records=10)
    with pytest.raises(DatasetValidationError):
        parse_csv_bytes(b"\xff\xfeinvalid", max_records=10)
    with pytest.raises(DatasetValidationError):
        parse_csv_bytes(b"col\x00name\nvalue", max_records=10)
    with pytest.raises(DatasetValidationError):
        parse_json_bytes(b"{broken-json", max_records=10)
    with pytest.raises(DatasetValidationError):
        parse_json_bytes(b"[]", max_records=10)
    with pytest.raises(DatasetValidationError):
        parse_json_bytes(json.dumps({"wrong_key": [1, 2]}).encode("utf-8"), max_records=10)
    with pytest.raises(DatasetPayloadTooLargeError):
        parse_csv_bytes(b"text\nrow1\nrow2\nrow3", max_records=2)


def test_cleaning_preserves_emojis_breaks_and_punctuation_while_stripping_control_chars() -> None:
    raw = ParsedRawRecord(
        source_row_number=2,
        raw_fields={
            "content": "  Hook line!\x07\r\n\r\n\r\nParagraph   two 🚀 — steady gains.  ",
            "topic": "N/A",
            "likes": "42",
        },
    )
    cleaned = clean_record(raw)
    assert cleaned.cleaned_fields["content"] == "Hook line!\n\nParagraph two 🚀 — steady gains."
    assert cleaned.cleaned_fields["topic"] is None
    assert "control_chars_removed" in cleaned.cleaning_ops
    assert "newlines_normalized" in cleaned.cleaning_ops
    assert "extra_whitespace_collapsed" in cleaned.cleaning_ops
    assert "null_values_standardized" in cleaned.cleaning_ops


def test_normalization_aliases_warnings_and_deduplication() -> None:
    raw_bytes = (
        "headline,body,topic_category,writing_tone,target_audience,tags,like_count,engagement,published_at\n"
        '"Post A","Strong   engineering post 🚀!","Backend","analytical","Devs","#FastAPI, bad!tag, Python",120,4.5,2026-10-01\n'
        '"Post A dup","strong engineering post 🚀!",,"analytical",,,,,\n'
        '"Bad metrics","Second unique post","ML","educational","Founders","#AI",not_a_number,-3,not-a-date\n'
        '"Empty content row","   ","Backend","formal","All",,,,\n'
    ).encode("utf-8")

    result = run_processing_pipeline(
        raw_bytes,
        file_format="csv",
        max_records=100,
        duplicate_strategy="keep_first",
    )

    assert result.status == "partial_success"
    assert result.total_records == 4
    assert result.valid_records == 3
    assert result.invalid_records == 1
    assert result.duplicate_records == 1
    assert result.processed_records == 2

    first, second = result.accepted_records
    assert first.title == "Post A"
    assert first.original_content == "Strong   engineering post 🚀!"
    assert first.content == "Strong engineering post 🚀!"
    assert first.hashtags == ["#FastAPI", "#Python"]
    assert first.likes == 120
    assert first.engagement == 4.5
    assert first.record_created_at is not None

    # Invalid numeric/date fields warn and store None rather than inventing replacements
    assert second.likes is None
    assert second.engagement is None
    assert second.record_created_at is None
    codes = [issue.code for issue in result.issues]
    assert "MISSING_CONTENT" in codes
    assert "DUPLICATE_RECORD_SKIPPED" in codes
    assert "MALFORMED_HASHTAG_DROPPED" in codes
    assert "INVALID_NUMERIC_VALUE" in codes
    assert "INVALID_DATE_VALUE" in codes

    # Metadata generated honestly from actual rows
    assert result.metadata_json["topic_distribution"] == {"Backend": 1, "ML": 1}
    assert result.metadata_json["engagement_statistics"]["likes"] == {
        "count": 1,
        "min": 120.0,
        "max": 120.0,
        "avg": 120.0,
    }
    assert result.metadata_json["date_range"] is not None

    # Error strategy raises on duplicate
    c1 = clean_record(ParsedRawRecord(1, {"content": "Same Text"}))
    c2 = clean_record(ParsedRawRecord(2, {"content": "  same   text "}))
    n1, _, _ = normalize_record(c1)
    n2, _, _ = normalize_record(c2)
    assert n1 is not None and n2 is not None
    with pytest.raises(DatasetValidationError):
        deduplicate_records([n1, n2], strategy="error")


def test_metadata_leaves_absent_optional_distributions_none() -> None:
    raw = json.dumps([{"post": "Minimal post without optional fields."}]).encode("utf-8")
    result = run_processing_pipeline(
        raw, file_format="json", max_records=10, duplicate_strategy="keep_first"
    )
    assert result.status == "completed"
    assert result.metadata_json["topic_distribution"] is None
    assert result.metadata_json["tone_distribution"] is None
    assert result.metadata_json["audience_distribution"] is None
    assert result.metadata_json["date_range"] is None
    assert result.metadata_json["engagement_statistics"] is None


# ---------------------------------------------------------------------------
# 2. API, Ownership Isolation, Batch Persistence, Reprocess & Cascade Delete
# ---------------------------------------------------------------------------


def test_dataset_api_upload_list_records_reprocess_ownership_and_delete(tmp_path: Path) -> None:
    client, settings, storage_dir = _make_dataset_app(tmp_path, DATASET_BATCH_SIZE=2)
    with client:
        _ensure_tables(client)

        # Auth required on every dataset endpoint
        assert client.get("/api/v1/datasets").status_code == 401
        assert (
            client.post(
                "/api/v1/datasets/upload",
                files={"file": ("a.csv", b"content\nhello", "text/csv")},
            ).status_code
            == 401
        )

        owner_a = _register_headers(client, "owner_a@postpilot.ai")
        owner_b = _register_headers(client, "owner_b@postpilot.ai")

        # Security checks: unsupported extension, oversized file, invalid UTF-8
        bad_ext = client.post(
            "/api/v1/datasets/upload",
            headers=owner_a,
            files={"file": ("../../payload.exe", b"MZ", "application/octet-stream")},
        )
        assert bad_ext.status_code == 400
        assert bad_ext.json()["error_code"] == "UNSUPPORTED_FILE_FORMAT"

        oversized = client.post(
            "/api/v1/datasets/upload",
            headers=owner_a,
            files={"file": ("huge.csv", b"a" * (settings.DATASET_MAX_UPLOAD_BYTES + 10), "text/csv")},
        )
        assert oversized.status_code == 413

        # Upload CSV with 5 valid unique rows + 1 duplicate + 1 invalid row (batch_size=2 exercises multi-batch flush)
        csv_payload = (
            "post_content,topic,likes\n"
            '"First unique engineering insight",Engineering,10\n'
            '"Second unique architecture tip",Architecture,20\n'
            '"third unique   testing tip",Testing,30\n'
            '"Fourth unique database note",Database,40\n'
            '"Fifth unique security note",Security,50\n'
            '"First unique engineering insight",Engineering,10\n'
            '"   ",Engineering,5\n'
        ).encode("utf-8")

        up_resp = client.post(
            "/api/v1/datasets/upload",
            headers=owner_a,
            data={"name": "Engineering Batch CSV"},
            files={"file": ("..\\evilpath\\engineering.csv", csv_payload, "text/csv")},
        )
        assert up_resp.status_code == 201
        ds = up_resp.json()
        dataset_id = ds["id"]
        assert ds["name"] == "Engineering Batch CSV"
        assert ds["original_filename"] == "engineering.csv"  # path stripped cleanly
        assert ds["status"] == "partial_success"
        assert ds["total_records"] == 7
        assert ds["valid_records"] == 6
        assert ds["invalid_records"] == 1
        assert ds["duplicate_records"] == 1
        assert ds["processed_records"] == 5
        assert ds["can_reprocess"] is True
        assert ds["metadata"]["topic_distribution"]["Engineering"] == 1

        # All-invalid dataset reports status='failed' honestly
        failed_up = client.post(
            "/api/v1/datasets/upload",
            headers=owner_a,
            files={"file": ("bad_rows.json", json.dumps([{"topic": "Missing text"}]).encode("utf-8"), "application/json")},
        )
        assert failed_up.status_code == 201
        assert failed_up.json()["status"] == "failed"
        assert failed_up.json()["processed_records"] == 0

        # List datasets scoped strictly to owner_a
        list_a = client.get("/api/v1/datasets?sort_by=name&sort_order=asc", headers=owner_a)
        assert list_a.status_code == 200
        assert list_a.json()["total"] == 2
        assert client.get("/api/v1/datasets", headers=owner_b).json()["total"] == 0

        # Records pagination (page_size=2 across 5 records -> 3 pages)
        recs_p1 = client.get(
            f"/api/v1/datasets/{dataset_id}/records?page=1&page_size=2", headers=owner_a
        )
        assert recs_p1.status_code == 200
        assert recs_p1.json()["total"] == 5
        assert len(recs_p1.json()["items"]) == 2
        recs_p3 = client.get(
            f"/api/v1/datasets/{dataset_id}/records?page=3&page_size=2", headers=owner_a
        )
        assert len(recs_p3.json()["items"]) == 1

        # Cross-user ownership denial (Owner B gets 403)
        assert client.get(f"/api/v1/datasets/{dataset_id}", headers=owner_b).status_code == 403
        assert client.get(f"/api/v1/datasets/{dataset_id}/records", headers=owner_b).status_code == 403
        assert client.post(f"/api/v1/datasets/{dataset_id}/reprocess", headers=owner_b).status_code == 403
        assert client.delete(f"/api/v1/datasets/{dataset_id}", headers=owner_b).status_code == 403

        # Reprocess succeeds cleanly without duplicate-insert constraint errors
        reproc = client.post(f"/api/v1/datasets/{dataset_id}/reprocess", headers=owner_a)
        assert reproc.status_code == 200
        assert reproc.json()["processed_records"] == 5

        # Delete dataset cascades records and removes retained storage file
        stored_files_before = list(storage_dir.glob("*"))
        assert len(stored_files_before) == 2

        del_resp = client.delete(f"/api/v1/datasets/{dataset_id}", headers=owner_a)
        assert del_resp.status_code == 200
        assert client.get(f"/api/v1/datasets/{dataset_id}", headers=owner_a).status_code == 404

        async def _count_records() -> int:
            async with client.app.state.db.session_factory() as session:
                stmt = select(func.count(DatasetRecord.id)).where(
                    DatasetRecord.dataset_id == uuid.UUID(dataset_id)
                )
                return int((await session.execute(stmt)).scalar_one())

        assert asyncio.run(_count_records()) == 0
        assert len(list(storage_dir.glob("*"))) == 1


def test_dataset_upload_rolls_back_and_cleans_file_on_persistence_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _settings, storage_dir = _make_dataset_app(tmp_path)
    with client:
        _ensure_tables(client)
        headers = _register_headers(client, "rollback@postpilot.ai")

        from app.repositories.dataset_repository import DatasetRepository

        async def _boom(*_args: Any, **_kwargs: Any) -> None:
            raise RuntimeError("Simulated DB failure")

        monkeypatch.setattr(DatasetRepository, "replace_records_in_batches", _boom)

        resp = client.post(
            "/api/v1/datasets/upload",
            headers=headers,
            files={"file": ("posts.csv", b"content\nHello world post", "text/csv")},
        )
        assert resp.status_code == 503
        assert resp.json()["error_code"] == "DATASET_PERSISTENCE_ERROR"

        async def _count_datasets() -> int:
            async with client.app.state.db.session_factory() as session:
                return int((await session.execute(select(func.count(Dataset.id)))).scalar_one())

        assert asyncio.run(_count_datasets()) == 0
        assert list(storage_dir.glob("*")) == []
