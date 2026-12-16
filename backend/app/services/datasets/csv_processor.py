"""Safe UTF-8/BOM CSV parser for Stage 7 LinkedIn post datasets."""

from __future__ import annotations

import csv
import io

from app.services.datasets.base import (
    DatasetPayloadTooLargeError,
    DatasetValidationError,
    ParsedDatasetFile,
    ParsedRawRecord,
)


def parse_csv_bytes(raw_bytes: bytes, *, max_records: int) -> ParsedDatasetFile:
    """Decode and parse UTF-8 CSV bytes safely while enforcing row limits."""
    if not raw_bytes or not raw_bytes.strip():
        raise DatasetValidationError(
            "Uploaded CSV file is empty.", error_code="EMPTY_DATASET_FILE"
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
            "Dataset CSV file must be valid UTF-8 encoded text.",
            error_code="INVALID_UTF8_ENCODING",
        ) from exc

    stream = io.StringIO(decoded, newline="")
    reader = csv.reader(stream)

    try:
        header_row = next(reader, None)
    except csv.Error as exc:
        raise DatasetValidationError(
            f"Malformed CSV header: {exc}", error_code="MALFORMED_CSV"
        ) from exc

    if header_row is None:
        raise DatasetValidationError(
            "Uploaded CSV file contains no header row.", error_code="EMPTY_DATASET_FILE"
        )

    headers = [col.strip() for col in header_row]
    if not any(headers):
        raise DatasetValidationError(
            "CSV header row contains no usable column names.",
            error_code="INVALID_CSV_HEADER",
        )

    deduped_headers: list[str] = []
    seen_counts: dict[str, int] = {}
    for idx, col in enumerate(headers):
        name = col or f"column_{idx + 1}"
        count = seen_counts.get(name, 0) + 1
        seen_counts[name] = count
        deduped_headers.append(name if count == 1 else f"{name}_{count}")

    parsed_records: list[ParsedRawRecord] = []
    try:
        for row_number, row in enumerate(reader, start=2):
            # Skip completely empty trailing blank lines safely? Keep record count accurate if values exist.
            if not row or all(cell == "" for cell in row):
                continue
            if len(parsed_records) >= max_records:
                raise DatasetPayloadTooLargeError(
                    f"CSV dataset exceeds the maximum limit of {max_records} records.",
                    error_code="DATASET_RECORD_LIMIT_EXCEEDED",
                )

            raw_fields: dict[str, object] = {}
            for col_idx, header in enumerate(deduped_headers):
                raw_fields[header] = row[col_idx] if col_idx < len(row) else None
            if len(row) > len(deduped_headers):
                raw_fields["extra_unmapped_cells"] = row[len(deduped_headers) :]

            parsed_records.append(ParsedRawRecord(source_row_number=row_number, raw_fields=raw_fields))
    except csv.Error as exc:
        raise DatasetValidationError(
            f"Malformed CSV data: {exc}", error_code="MALFORMED_CSV"
        ) from exc

    if not parsed_records:
        raise DatasetValidationError(
            "CSV file contains headers but no data rows.",
            error_code="EMPTY_DATASET_RECORDS",
        )

    return ParsedDatasetFile(
        file_format="csv",
        available_columns=deduped_headers,
        records=parsed_records,
    )
