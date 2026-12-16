"""Safe UTF-8 JSON parser supporting record arrays and documented wrapper keys."""

from __future__ import annotations

import json
from typing import Any

from app.services.datasets.base import (
    DatasetPayloadTooLargeError,
    DatasetValidationError,
    ParsedDatasetFile,
    ParsedRawRecord,
)

SUPPORTED_JSON_CONTAINER_KEYS: tuple[str, ...] = (
    "records",
    "posts",
    "data",
    "items",
    "dataset",
)


def parse_json_bytes(raw_bytes: bytes, *, max_records: int) -> ParsedDatasetFile:
    """Decode and parse UTF-8 JSON dataset bytes safely."""
    if not raw_bytes or not raw_bytes.strip():
        raise DatasetValidationError(
            "Uploaded JSON file is empty.", error_code="EMPTY_DATASET_FILE"
        )
    if b"\x00" in raw_bytes:
        raise DatasetValidationError(
            "Uploaded file contains invalid binary NUL bytes.",
            error_code="INVALID_FILE_CONTENT",
        )

    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DatasetValidationError(
            "Dataset JSON file must be valid UTF-8 encoded text.",
            error_code="INVALID_UTF8_ENCODING",
        ) from exc

    try:
        loaded: Any = json.loads(decoded)
    except json.JSONDecodeError as exc:
        raise DatasetValidationError(
            "Uploaded file contains malformed JSON.", error_code="MALFORMED_JSON"
        ) from exc

    raw_items: list[Any] | None = None
    if isinstance(loaded, list):
        raw_items = loaded
    elif isinstance(loaded, dict):
        for key in SUPPORTED_JSON_CONTAINER_KEYS:
            candidate = loaded.get(key)
            if isinstance(candidate, list):
                raw_items = candidate
                break

    if raw_items is None:
        raise DatasetValidationError(
            "JSON dataset must be an array of objects or an object with a supported list key "
            f"({', '.join(SUPPORTED_JSON_CONTAINER_KEYS)}).",
            error_code="UNSUPPORTED_JSON_STRUCTURE",
        )

    if len(raw_items) == 0:
        raise DatasetValidationError(
            "JSON dataset contains no records.", error_code="EMPTY_DATASET_RECORDS"
        )

    if len(raw_items) > max_records:
        raise DatasetPayloadTooLargeError(
            f"JSON dataset exceeds the maximum limit of {max_records} records.",
            error_code="DATASET_RECORD_LIMIT_EXCEEDED",
        )

    columns_seen: list[str] = []
    column_set: set[str] = set()
    parsed_records: list[ParsedRawRecord] = []

    for idx, entry in enumerate(raw_items, start=1):
        if not isinstance(entry, dict):
            parsed_records.append(
                ParsedRawRecord(
                    source_row_number=idx,
                    raw_fields={"__invalid_record__": entry},
                )
            )
            continue

        row_dict: dict[str, Any] = {}
        for k, v in entry.items():
            key_str = str(k).strip()
            if not key_str:
                continue
            row_dict[key_str] = v
            if key_str not in column_set:
                column_set.add(key_str)
                columns_seen.append(key_str)

        parsed_records.append(ParsedRawRecord(source_row_number=idx, raw_fields=row_dict))

    return ParsedDatasetFile(
        file_format="json",
        available_columns=columns_seen,
        records=parsed_records,
    )
