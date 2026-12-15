"""Add users, refresh_token_sessions, and nullable user_id ownership columns.

Revision ID: 0002_add_users_and_auth
Revises: 0001_initial_schema
Create Date: 2026-12-15 23:05:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0002_add_users_and_auth"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create users and refresh_token_sessions tables and add user_id foreign keys."""
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    op.create_table(
        "refresh_token_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("family_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.String(length=64), nullable=True),
        sa.Column("replaced_by_jti", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_refresh_token_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_token_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_token_sessions_token_hash")),
    )
    op.create_index(
        op.f("ix_refresh_token_sessions_expires_at"),
        "refresh_token_sessions",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_refresh_token_sessions_family_id"),
        "refresh_token_sessions",
        ["family_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_refresh_token_sessions_jti"),
        "refresh_token_sessions",
        ["jti"],
        unique=True,
    )
    op.create_index(
        op.f("ix_refresh_token_sessions_revoked_at"),
        "refresh_token_sessions",
        ["revoked_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_refresh_token_sessions_user_id"),
        "refresh_token_sessions",
        ["user_id"],
        unique=False,
    )

    with op.batch_alter_table("persona_profiles") as batch_op:
        batch_op.add_column(sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=True))
        batch_op.create_index(
            op.f("ix_persona_profiles_user_id"), ["user_id"], unique=False
        )
        batch_op.create_foreign_key(
            op.f("fk_persona_profiles_user_id_users"),
            "users",
            ["user_id"],
            ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("comparison_sessions") as batch_op:
        batch_op.add_column(sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=True))
        batch_op.create_index(
            op.f("ix_comparison_sessions_user_id"), ["user_id"], unique=False
        )
        batch_op.create_foreign_key(
            op.f("fk_comparison_sessions_user_id_users"),
            "users",
            ["user_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    """Remove user_id foreign keys and drop refresh_token_sessions and users tables."""
    with op.batch_alter_table("comparison_sessions") as batch_op:
        batch_op.drop_constraint(
            op.f("fk_comparison_sessions_user_id_users"), type_="foreignkey"
        )
        batch_op.drop_index(op.f("ix_comparison_sessions_user_id"))
        batch_op.drop_column("user_id")

    with op.batch_alter_table("persona_profiles") as batch_op:
        batch_op.drop_constraint(
            op.f("fk_persona_profiles_user_id_users"), type_="foreignkey"
        )
        batch_op.drop_index(op.f("ix_persona_profiles_user_id"))
        batch_op.drop_column("user_id")

    op.drop_index(
        op.f("ix_refresh_token_sessions_user_id"), table_name="refresh_token_sessions"
    )
    op.drop_index(
        op.f("ix_refresh_token_sessions_revoked_at"), table_name="refresh_token_sessions"
    )
    op.drop_index(
        op.f("ix_refresh_token_sessions_jti"), table_name="refresh_token_sessions"
    )
    op.drop_index(
        op.f("ix_refresh_token_sessions_family_id"), table_name="refresh_token_sessions"
    )
    op.drop_index(
        op.f("ix_refresh_token_sessions_expires_at"), table_name="refresh_token_sessions"
    )
    op.drop_table("refresh_token_sessions")

    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
