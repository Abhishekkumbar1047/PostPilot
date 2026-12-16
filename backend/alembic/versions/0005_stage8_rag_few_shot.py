"""Add dataset_indexes table and GenerationRun retrieval_metadata for Stage 8 RAG.

Revision ID: 0005_stage8_rag_few_shot
Revises: 0004_stage7_datasets
Create Date: 2026-12-16 19:15:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0005_stage8_rag_few_shot"
down_revision: Union[str, Sequence[str], None] = "0004_stage7_datasets"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _jsonb_compat() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    """Create dataset_indexes table and add retrieval_metadata column to generation_runs."""
    op.create_table(
        "dataset_indexes",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("dataset_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("embedding_model", sa.String(length=200), nullable=False),
        sa.Column("embedding_dimension", sa.Integer(), nullable=False),
        sa.Column("vector_count", sa.Integer(), nullable=False),
        sa.Column("indexed_records", sa.Integer(), nullable=False),
        sa.Column("skipped_records", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=True),
        sa.Column("index_metadata", _jsonb_compat(), nullable=False),
        sa.Column("last_indexed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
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
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_dataset_indexes_dataset_id_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_dataset_indexes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dataset_indexes")),
    )
    op.create_index(
        op.f("ix_dataset_indexes_dataset_id"),
        "dataset_indexes",
        ["dataset_id"],
        unique=True,
    )
    op.create_index(
        op.f("ix_dataset_indexes_status"),
        "dataset_indexes",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_dataset_indexes_user_id"),
        "dataset_indexes",
        ["user_id"],
        unique=False,
    )

    with op.batch_alter_table("generation_runs") as batch_op:
        batch_op.add_column(sa.Column("retrieval_metadata", _jsonb_compat(), nullable=True))


def downgrade() -> None:
    """Drop Stage 8 retrieval_metadata column and dataset_indexes table."""
    with op.batch_alter_table("generation_runs") as batch_op:
        batch_op.drop_column("retrieval_metadata")

    op.drop_index(op.f("ix_dataset_indexes_user_id"), table_name="dataset_indexes")
    op.drop_index(op.f("ix_dataset_indexes_status"), table_name="dataset_indexes")
    op.drop_index(op.f("ix_dataset_indexes_dataset_id"), table_name="dataset_indexes")
    op.drop_table("dataset_indexes")
