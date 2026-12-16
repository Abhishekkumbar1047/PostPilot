"""Add fine_tuning_jobs and fine_tuned_adapters tables for Stage 9 LoRA/QLoRA support.

Revision ID: 0006_stage9_finetuning
Revises: 0005_stage8_rag_few_shot
Create Date: 2026-12-16 19:30:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0006_stage9_finetuning"
down_revision: Union[str, Sequence[str], None] = "0005_stage8_rag_few_shot"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _jsonb_compat() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    """Create fine_tuning_jobs and fine_tuned_adapters tables with ownership FKs & indexes."""
    op.create_table(
        "fine_tuning_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_dataset_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("job_name", sa.String(length=200), nullable=False),
        sa.Column("method", sa.String(length=16), nullable=False),
        sa.Column("base_model", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("dataset_stats", _jsonb_compat(), nullable=False),
        sa.Column("config_json", _jsonb_compat(), nullable=False),
        sa.Column("hardware_snapshot", _jsonb_compat(), nullable=False),
        sa.Column("metrics_json", _jsonb_compat(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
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
            ["source_dataset_id"],
            ["datasets.id"],
            name=op.f("fk_fine_tuning_jobs_source_dataset_id_datasets"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_fine_tuning_jobs_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fine_tuning_jobs")),
    )
    op.create_index(
        op.f("ix_fine_tuning_jobs_method"), "fine_tuning_jobs", ["method"], unique=False
    )
    op.create_index(
        op.f("ix_fine_tuning_jobs_source_dataset_id"),
        "fine_tuning_jobs",
        ["source_dataset_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_fine_tuning_jobs_status"), "fine_tuning_jobs", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_fine_tuning_jobs_user_id"), "fine_tuning_jobs", ["user_id"], unique=False
    )

    op.create_table(
        "fine_tuned_adapters",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("source_dataset_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("method", sa.String(length=16), nullable=False),
        sa.Column("base_model", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=True),
        sa.Column("config_json", _jsonb_compat(), nullable=False),
        sa.Column("compatibility_json", _jsonb_compat(), nullable=False),
        sa.Column("training_metrics", _jsonb_compat(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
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
            ["job_id"],
            ["fine_tuning_jobs.id"],
            name=op.f("fk_fine_tuned_adapters_job_id_fine_tuning_jobs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_dataset_id"],
            ["datasets.id"],
            name=op.f("fk_fine_tuned_adapters_source_dataset_id_datasets"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_fine_tuned_adapters_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fine_tuned_adapters")),
        sa.UniqueConstraint("job_id", name=op.f("uq_fine_tuned_adapters_job_id")),
    )
    op.create_index(
        op.f("ix_fine_tuned_adapters_method"),
        "fine_tuned_adapters",
        ["method"],
        unique=False,
    )
    op.create_index(
        op.f("ix_fine_tuned_adapters_source_dataset_id"),
        "fine_tuned_adapters",
        ["source_dataset_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_fine_tuned_adapters_status"),
        "fine_tuned_adapters",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_fine_tuned_adapters_user_id"),
        "fine_tuned_adapters",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop Stage 9 fine_tuned_adapters and fine_tuning_jobs tables cleanly."""
    op.drop_index(op.f("ix_fine_tuned_adapters_user_id"), table_name="fine_tuned_adapters")
    op.drop_index(op.f("ix_fine_tuned_adapters_status"), table_name="fine_tuned_adapters")
    op.drop_index(
        op.f("ix_fine_tuned_adapters_source_dataset_id"), table_name="fine_tuned_adapters"
    )
    op.drop_index(op.f("ix_fine_tuned_adapters_method"), table_name="fine_tuned_adapters")
    op.drop_table("fine_tuned_adapters")

    op.drop_index(op.f("ix_fine_tuning_jobs_user_id"), table_name="fine_tuning_jobs")
    op.drop_index(op.f("ix_fine_tuning_jobs_status"), table_name="fine_tuning_jobs")
    op.drop_index(
        op.f("ix_fine_tuning_jobs_source_dataset_id"), table_name="fine_tuning_jobs"
    )
    op.drop_index(op.f("ix_fine_tuning_jobs_method"), table_name="fine_tuning_jobs")
    op.drop_table("fine_tuning_jobs")
