"""Add datasets and dataset_records tables for Stage 7 dataset processing.

Revision ID: 0004_stage7_datasets
Revises: 0003_stage6_generation_support
Create Date: 2026-12-16 18:45:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004_stage7_datasets"
down_revision: Union[str, Sequence[str], None] = "0003_stage6_generation_support"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _jsonb_compat() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    """Create datasets and dataset_records tables with ownership FKs and constraints."""
    op.create_table(
        "datasets",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_filename", sa.String(length=255), nullable=True),
        sa.Column("file_format", sa.String(length=16), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("total_records", sa.Integer(), nullable=False),
        sa.Column("valid_records", sa.Integer(), nullable=False),
        sa.Column("invalid_records", sa.Integer(), nullable=False),
        sa.Column("duplicate_records", sa.Integer(), nullable=False),
        sa.Column("processed_records", sa.Integer(), nullable=False),
        sa.Column("batch_size", sa.Integer(), nullable=False),
        sa.Column("processing_duration_ms", sa.Integer(), nullable=False),
        sa.Column("metadata_json", _jsonb_compat(), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_datasets_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_datasets")),
    )
    op.create_index(op.f("ix_datasets_status"), "datasets", ["status"], unique=False)
    op.create_index(op.f("ix_datasets_user_id"), "datasets", ["user_id"], unique=False)

    op.create_table(
        "dataset_records",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("dataset_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("original_content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=True),
        sa.Column("hashtags", _jsonb_compat(), nullable=False),
        sa.Column("topic", sa.String(length=150), nullable=True),
        sa.Column("tone", sa.String(length=80), nullable=True),
        sa.Column("audience", sa.String(length=150), nullable=True),
        sa.Column("engagement", sa.Float(), nullable=True),
        sa.Column("likes", sa.Integer(), nullable=True),
        sa.Column("comments", sa.Integer(), nullable=True),
        sa.Column("shares", sa.Integer(), nullable=True),
        sa.Column("record_created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("extra_fields", _jsonb_compat(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_dataset_records_dataset_id_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_dataset_records_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dataset_records")),
        sa.UniqueConstraint(
            "dataset_id", "content_hash", name="uq_dataset_records_dataset_hash"
        ),
        sa.UniqueConstraint(
            "dataset_id", "source_row_number", name="uq_dataset_records_dataset_row"
        ),
    )
    op.create_index(
        op.f("ix_dataset_records_content_hash"),
        "dataset_records",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_dataset_records_dataset_id"),
        "dataset_records",
        ["dataset_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_dataset_records_topic"),
        "dataset_records",
        ["topic"],
        unique=False,
    )
    op.create_index(
        op.f("ix_dataset_records_user_id"),
        "dataset_records",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop dataset_records and datasets tables cleanly."""
    op.drop_index(op.f("ix_dataset_records_user_id"), table_name="dataset_records")
    op.drop_index(op.f("ix_dataset_records_topic"), table_name="dataset_records")
    op.drop_index(op.f("ix_dataset_records_dataset_id"), table_name="dataset_records")
    op.drop_index(op.f("ix_dataset_records_content_hash"), table_name="dataset_records")
    op.drop_table("dataset_records")

    op.drop_index(op.f("ix_datasets_user_id"), table_name="datasets")
    op.drop_index(op.f("ix_datasets_status"), table_name="datasets")
    op.drop_table("datasets")
