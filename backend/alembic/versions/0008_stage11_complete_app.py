"""Add Stage 11 user preferences, soft-delete post column, and user activity tracking.

Revision ID: 0008_stage11_complete_app
Revises: 0007_stage10_evaluation
Create Date: 2026-12-16 20:50:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0008_stage11_complete_app"
down_revision: Union[str, Sequence[str], None] = "0007_stage10_evaluation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _jsonb_compat() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    """Add users.preferences_json, generated_posts.deleted_at, and user_activities table."""
    op.add_column(
        "users",
        sa.Column(
            "preferences_json",
            _jsonb_compat(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
    )

    op.add_column(
        "generated_posts",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        op.f("ix_generated_posts_deleted_at"),
        "generated_posts",
        ["deleted_at"],
        unique=False,
    )

    op.create_table(
        "user_activities",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=True),
        sa.Column("resource_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("dedup_key", sa.String(length=128), nullable=True),
        sa.Column("metadata_json", _jsonb_compat(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_activities_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_activities")),
        sa.UniqueConstraint(
            "user_id",
            "event_type",
            "dedup_key",
            name=op.f("uq_user_activities_dedup"),
        ),
    )
    op.create_index(
        op.f("ix_user_activities_event_type"),
        "user_activities",
        ["event_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_user_activities_resource_id"),
        "user_activities",
        ["resource_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_user_activities_user_id"),
        "user_activities",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_user_activities_user_created",
        "user_activities",
        ["user_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    """Reverse Stage 11 schema additions cleanly."""
    op.drop_index("ix_user_activities_user_created", table_name="user_activities")
    op.drop_index(op.f("ix_user_activities_user_id"), table_name="user_activities")
    op.drop_index(op.f("ix_user_activities_resource_id"), table_name="user_activities")
    op.drop_index(op.f("ix_user_activities_event_type"), table_name="user_activities")
    op.drop_table("user_activities")

    op.drop_index(op.f("ix_generated_posts_deleted_at"), table_name="generated_posts")
    op.drop_column("generated_posts", "deleted_at")

    op.drop_column("users", "preferences_json")
