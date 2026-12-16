"""English-scoped Flesch Reading Ease & Flesch-Kincaid Grade readability evaluator."""

from __future__ import annotations

import re

from app.services.evaluation.base import MetricResult, split_sentences, tokenize_words

_VOWEL_GROUP_RE = re.compile(r"[aeiouy]+", re.IGNORECASE)


def _count_english_syllables(word: str) -> int:
    cleaned = re.sub(r"[^a-z]", "", word.lower())
    if not cleaned:
        return 0
    if len(cleaned) <= 3:
        return 1
    groups = _VOWEL_GROUP_RE.findall(cleaned)
    count = len(groups)
    if cleaned.endswith("e") and not cleaned.endswith("le") and count > 1:
        count -= 1
    return max(1, count)


def compute_readability(generated_text: str, *, language: str = "en") -> MetricResult:
    """Compute Flesch Reading Ease for English text; reject unsupported languages honestly."""
    lang = (language or "en").strip().lower()
    if not lang.startswith("en"):
        return MetricResult(
            name="readability",
            status="unavailable",
            score=None,
            reason=f"Flesch Reading Ease is English-specific and unavailable for language '{language}'.",
            method_label="flesch_reading_ease_en",
            limitation="Calibrated strictly for English syllable/sentence patterns.",
        )

    words = [w for w in tokenize_words(generated_text) if any(ch.isalpha() for ch in w)]
    sentences = split_sentences(generated_text)
    if len(words) < 5 or not sentences:
        return MetricResult(
            name="readability",
            status="unavailable",
            score=None,
            reason="At least 5 alphabetic words are required for reliable Flesch readability scoring.",
            method_label="flesch_reading_ease_en",
            limitation="Calibrated strictly for English prose.",
        )

    syllables = sum(_count_english_syllables(w) for w in words)
    wps = len(words) / len(sentences)
    spw = syllables / len(words)
    flesch_ease = 206.835 - (1.015 * wps) - (84.6 * spw)
    fk_grade = (0.39 * wps) + (11.8 * spw) - 15.59

    # Clamp display score safely to sensible readability bounds
    ease_clamped = round(max(0.0, min(100.0, flesch_ease)), 2)
    grade_clamped = round(max(0.0, min(24.0, fk_grade)), 2)

    return MetricResult(
        name="readability",
        status="computed",
        score=ease_clamped,
        subscores={"flesch_reading_ease": ease_clamped, "flesch_kincaid_grade": grade_clamped},
        details={
            "language": "en",
            "word_count": len(words),
            "sentence_count": len(sentences),
            "syllable_count": syllables,
        },
        method_label="flesch_reading_ease_en",
        limitation="English-specific surface readability formula (target 55-75); not semantic clarity.",
    )
