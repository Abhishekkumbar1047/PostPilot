"""Add user ownership and Stage 6 post generation metadata columns.

Revision ID: 0003_stage6_generation_support
Revises: 0002_add_users_and_auth
Create Date: 2026-12-16 18:15:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003_stage6_generation_support"
down_revision: Union[str, Sequence[str], None] = "0002_add_users_and_auth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _json_list_type() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    """Allow standalone Stage 6 generation runs and store user-owned post metadata."""
    with op.batch_alter_table("generation_runs") as batch_op:
        batch_op.alter_column(
            "persona_id",
            existing_type=sa.Uuid(as_uuid=True),
            nullable=True,
        )
        batch_op.add_column(sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=True))
        batch_op.create_index(op.f("ix_generation_runs_user_id"), ["user_id"], unique=False)
        batch_op.create_foreign_key(
            op.f("fk_generation_runs_user_id_users"),
            "users",
            ["user_id"],
            ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("generated_posts") as batch_op:
        batch_op.add_column(sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=True))
        batch_op.add_column(sa.Column("topic", sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column("description", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("target_audience", sa.String(length=150), nullable=True))
        batch_op.add_column(sa.Column("writing_tone", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("post_format", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("content_length", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("hook", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("call_to_action", sa.String(length=300), nullable=True))
        batch_op.add_column(sa.Column("hashtags", _json_list_type(), nullable=True))
        batch_op.create_index(op.f("ix_generated_posts_user_id"), ["user_id"], unique=False)
        batch_op.create_foreign_key(
            op.f("fk_generated_posts_user_id_users"),
            "users",
            ["user_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    """Revert Stage 6 generation metadata and ownership columns."""
    with op.batch_alter_table("generated_posts") as batch_op:
        batch_op.drop_constraint(
            op.f("fk_generated_posts_user_id_users"), type_="foreignkey"
        )
        batch_op.drop_index(op.f("ix_generated_posts_user_id"))
        batch_op.drop_column("hashtags")
        batch_op.drop_column("call_to_action")
        batch_op.drop_column("hook")
        batch_op.drop_column("content_length")
        batch_op.drop_column("post_format")
        batch_op.drop_column("writing_tone")
        batch_op.drop_column("target_audience")
        batch_op.drop_column("description")
        batch_op.drop_column("topic")
        batch_op.drop_column("user_id")

    with op.batch_alter_table("generation_runs") as batch_op:
        batch_op.drop_constraint(
            op.f("fk_generation_runs_user_id_users"), type_="foreignkey"
        )
        batch_op.drop_index(op.f("ix_generation_runs_user_id"))
        batch_op.drop_column("user_id")
        batch_op.alter_column(
            "persona_id",
            existing_type=sa.Uuid(as_uuid=True),
            nullable=False,
        )
