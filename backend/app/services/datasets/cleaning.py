"""Configurable text and metadata cleaning preserving LinkedIn formatting and emojis."""

from __future__ import annotations

import re
from typing import Any

from app.services.datasets.base import CleanedRecord, ParsedRawRecord

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_HORIZONTAL_SPACES_RE = re.compile(r"[ \t]{2,}")
_EXCESS_BLANK_LINES_RE = re.compile(r"\n{3,}")
_NULL_LITERALS = {"", "null", "none", "n/a", "na", "nan", "undefined"}


def _clean_text_preserving_formatting(text: str, ops: set[str]) -> str:
    cleaned = text
    no_ctrl = _CONTROL_CHARS_RE.sub("", cleaned)
    if no_ctrl != cleaned:
        ops.add("control_chars_removed")
        cleaned = no_ctrl

    norm_newlines = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    if norm_newlines != cleaned:
        ops.add("newlines_normalized")
        cleaned = norm_newlines

    # Normalize repeated horizontal spaces per line while preserving paragraph structure & emojis
    lines = []
    space_changed = False
    for line in cleaned.split("\n"):
        collapsed = _HORIZONTAL_SPACES_RE.sub(" ", line).strip()
        if collapsed != line:
            space_changed = True
        lines.append(collapsed)
    if space_changed:
        ops.add("extra_whitespace_collapsed")
    rejoined = "\n".join(lines)

    collapsed_breaks = _EXCESS_BLANK_LINES_RE.sub("\n\n", rejoined)
    if collapsed_breaks != rejoined:
        ops.add("extra_whitespace_collapsed")

    trimmed = collapsed_breaks.strip()
    if trimmed != text and "extra_whitespace_collapsed" not in ops:
        ops.add("whitespace_trimmed")
    return trimmed


def clean_record(raw: ParsedRawRecord) -> CleanedRecord:
    """Clean raw record fields cleanly without mutating the source dictionary."""
    if "__invalid_record__" in raw.raw_fields:
        return CleanedRecord(
            source_row_number=raw.source_row_number,
            original_fields=dict(raw.raw_fields),
            cleaned_fields={},
            cleaning_ops=[],
            is_invalid_structure=True,
        )

    ops: set[str] = set()
    cleaned_fields: dict[str, Any] = {}

    for key, val in raw.raw_fields.items():
        if val is None:
            cleaned_fields[key] = None
            continue

        if isinstance(val, str):
            text_cleaned = _clean_text_preserving_formatting(val, ops)
            if text_cleaned.lower() in _NULL_LITERALS:
                if val.strip() != "":
                    ops.add("null_values_standardized")
                cleaned_fields[key] = None
            else:
                cleaned_fields[key] = text_cleaned
        elif isinstance(val, list):
            cleaned_items: list[Any] = []
            for item in val:
                if isinstance(item, str):
                    c = _clean_text_preserving_formatting(item, ops)
                    if c.lower() not in _NULL_LITERALS:
                        cleaned_items.append(c)
                    else:
                        ops.add("null_values_standardized")
                elif item is not None:
                    cleaned_items.append(item)
            cleaned_fields[key] = cleaned_items
        else:
            cleaned_fields[key] = val

    return CleanedRecord(
        source_row_number=raw.source_row_number,
        original_fields=dict(raw.raw_fields),
        cleaned_fields=cleaned_fields,
        cleaning_ops=sorted(ops),
        is_invalid_structure=False,
    )
