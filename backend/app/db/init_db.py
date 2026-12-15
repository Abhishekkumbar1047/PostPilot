"""Database connectivity verification and idempotent seed utilities."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.session import DatabaseManager
from app.models.persona import PersonaProfile

logger = get_logger(__name__)

DEFAULT_PERSONAS: list[dict[str, object]] = [
    {
        "name": "Pragmatic Staff Engineer",
        "role_title": "Staff Software Engineer",
        "industry": "Developer Tools & AI Infrastructure",
        "tone_tags": ["analytical", "candid", "concise"],
        "hook_style": "contrarian_observation",
        "formatting_rules": {
            "use_emojis": False,
            "max_hashtags": 3,
            "short_paragraphs": True,
            "include_cta": True,
        },
        "sample_voice_notes": "Lead with a concrete production lesson. Avoid buzzwords.",
        "is_default": True,
    },
]


async def verify_database_connection(db_manager: DatabaseManager) -> bool:
    """Return True if the configured database responds to a health query."""
    return (await db_manager.check_health()) == "connected"


async def seed_default_personas(session: AsyncSession) -> int:
    """Insert default persona profiles if they do not already exist."""
    inserted = 0
    for persona_data in DEFAULT_PERSONAS:
        existing = await session.scalar(
            select(PersonaProfile).where(PersonaProfile.name == persona_data["name"])
        )
        if existing is None:
            session.add(PersonaProfile(**persona_data))
            inserted += 1
    if inserted:
        await session.flush()
    return inserted
