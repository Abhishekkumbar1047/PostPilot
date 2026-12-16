"""Add Stage 10 evaluation datasets, examples, runs, results & human reviews tables.

Revision ID: 0007_stage10_evaluation
Revises: 0006_stage9_finetuning
Create Date: 2026-12-16 19:50:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0007_stage10_evaluation"
down_revision: Union[str, Sequence[str], None] = "0006_stage9_finetuning"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _jsonb_compat() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    """Create evaluation_datasets, evaluation_examples, evaluation_runs, evaluation_results, and human_evaluations."""
    op.create_table(
        "evaluation_datasets",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_dataset_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("split_seed", sa.Integer(), nullable=True),
        sa.Column("split_ratio", sa.Float(), nullable=True),
        sa.Column("total_examples", sa.Integer(), nullable=False),
        sa.Column("eligible_examples", sa.Integer(), nullable=False),
        sa.Column("excluded_examples", sa.Integer(), nullable=False),
        sa.Column("duplicates_removed", sa.Integer(), nullable=False),
        sa.Column("reference_count", sa.Integer(), nullable=False),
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
            ["source_dataset_id"],
            ["datasets.id"],
            name=op.f("fk_evaluation_datasets_source_dataset_id_datasets"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_evaluation_datasets_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_datasets")),
    )
    op.create_index(
        op.f("ix_evaluation_datasets_source_dataset_id"),
        "evaluation_datasets",
        ["source_dataset_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evaluation_datasets_user_id"),
        "evaluation_datasets",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "evaluation_examples",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evaluation_dataset_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_dataset_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("source_record_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("source_row_number", sa.Integer(), nullable=True),
        sa.Column("prompt_text", sa.Text(), nullable=False),
        sa.Column("topic", sa.String(length=300), nullable=False),
        sa.Column("target_audience", sa.String(length=150), nullable=False),
        sa.Column("writing_tone", sa.String(length=64), nullable=False),
        sa.Column("post_format", sa.String(length=64), nullable=False),
        sa.Column("content_length", sa.String(length=32), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=False),
        sa.Column("keywords", _jsonb_compat(), nullable=False),
        sa.Column("reference_post", sa.Text(), nullable=True),
        sa.Column("reference_metadata", _jsonb_compat(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("eligible", sa.Boolean(), nullable=False),
        sa.Column("exclusion_reason", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["evaluation_dataset_id"],
            ["evaluation_datasets.id"],
            name=op.f("fk_evaluation_examples_evaluation_dataset_id_evaluation_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_evaluation_examples_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_examples")),
    )
    op.create_index(
        op.f("ix_evaluation_examples_content_hash"),
        "evaluation_examples",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evaluation_examples_eligible"),
        "evaluation_examples",
        ["eligible"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evaluation_examples_evaluation_dataset_id"),
        "evaluation_examples",
        ["evaluation_dataset_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evaluation_examples_user_id"),
        "evaluation_examples",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "evaluation_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evaluation_dataset_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("run_name", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("selected_methods", _jsonb_compat(), nullable=False),
        sa.Column("selected_metrics", _jsonb_compat(), nullable=False),
        sa.Column("config_json", _jsonb_compat(), nullable=False),
        sa.Column("examples_total", sa.Integer(), nullable=False),
        sa.Column("examples_processed", sa.Integer(), nullable=False),
        sa.Column("examples_succeeded", sa.Integer(), nullable=False),
        sa.Column("examples_failed", sa.Integer(), nullable=False),
        sa.Column("metrics_summary", _jsonb_compat(), nullable=False),
        sa.Column("provenance_json", _jsonb_compat(), nullable=False),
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
            ["evaluation_dataset_id"],
            ["evaluation_datasets.id"],
            name=op.f("fk_evaluation_runs_evaluation_dataset_id_evaluation_datasets"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_evaluation_runs_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_runs")),
    )
    op.create_index(
        op.f("ix_evaluation_runs_evaluation_dataset_id"),
        "evaluation_runs",
        ["evaluation_dataset_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evaluation_runs_status"), "evaluation_runs", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_evaluation_runs_user_id"), "evaluation_runs", ["user_id"], unique=False
    )

    op.create_table(
        "evaluation_results",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evaluation_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evaluation_example_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("generation_run_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("method", sa.String(length=32), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=True),
        sa.Column("model_name", sa.String(length=150), nullable=True),
        sa.Column("adapter_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("generated_content", sa.Text(), nullable=True),
        sa.Column("hashtags", _jsonb_compat(), nullable=False),
        sa.Column("metrics_json", _jsonb_compat(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("retrieval_latency_ms", sa.Integer(), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["evaluation_example_id"],
            ["evaluation_examples.id"],
            name=op.f("fk_evaluation_results_evaluation_example_id_evaluation_examples"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["evaluation_run_id"],
            ["evaluation_runs.id"],
            name=op.f("fk_evaluation_results_evaluation_run_id_evaluation_runs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["generation_run_id"],
            ["generation_runs.id"],
            name=op.f("fk_evaluation_results_generation_run_id_generation_runs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_evaluation_results_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_results")),
    )
    op.create_index(
        op.f("ix_evaluation_results_evaluation_example_id"),
        "evaluation_results",
        ["evaluation_example_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evaluation_results_evaluation_run_id"),
        "evaluation_results",
        ["evaluation_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evaluation_results_method"),
        "evaluation_results",
        ["method"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evaluation_results_status"),
        "evaluation_results",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evaluation_results_user_id"),
        "evaluation_results",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "human_evaluations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evaluation_result_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evaluation_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("reviewer_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("relevance", sa.Integer(), nullable=False),
        sa.Column("readability", sa.Integer(), nullable=False),
        sa.Column("professional_tone", sa.Integer(), nullable=False),
        sa.Column("engagement_potential", sa.Integer(), nullable=False),
        sa.Column("originality", sa.Integer(), nullable=False),
        sa.Column("overall_quality", sa.Integer(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "relevance BETWEEN 1 AND 5", name=op.f("ck_human_evaluations_human_eval_relevance_range")
        ),
        sa.CheckConstraint(
            "readability BETWEEN 1 AND 5",
            name=op.f("ck_human_evaluations_human_eval_readability_range"),
        ),
        sa.CheckConstraint(
            "professional_tone BETWEEN 1 AND 5",
            name=op.f("ck_human_evaluations_human_eval_professional_tone_range"),
        ),
        sa.CheckConstraint(
            "engagement_potential BETWEEN 1 AND 5",
            name=op.f("ck_human_evaluations_human_eval_engagement_potential_range"),
        ),
        sa.CheckConstraint(
            "originality BETWEEN 1 AND 5",
            name=op.f("ck_human_evaluations_human_eval_originality_range"),
        ),
        sa.CheckConstraint(
            "overall_quality BETWEEN 1 AND 5",
            name=op.f("ck_human_evaluations_human_eval_overall_quality_range"),
        ),
        sa.ForeignKeyConstraint(
            ["evaluation_result_id"],
            ["evaluation_results.id"],
            name=op.f("fk_human_evaluations_evaluation_result_id_evaluation_results"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["evaluation_run_id"],
            ["evaluation_runs.id"],
            name=op.f("fk_human_evaluations_evaluation_run_id_evaluation_runs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_user_id"],
            ["users.id"],
            name=op.f("fk_human_evaluations_reviewer_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_human_evaluations")),
    )
    op.create_index(
        op.f("ix_human_evaluations_evaluation_result_id"),
        "human_evaluations",
        ["evaluation_result_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_human_evaluations_evaluation_run_id"),
        "human_evaluations",
        ["evaluation_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_human_evaluations_reviewer_user_id"),
        "human_evaluations",
        ["reviewer_user_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop Stage 10 evaluation tables cleanly."""
    op.drop_index(op.f("ix_human_evaluations_reviewer_user_id"), table_name="human_evaluations")
    op.drop_index(op.f("ix_human_evaluations_evaluation_run_id"), table_name="human_evaluations")
    op.drop_index(
        op.f("ix_human_evaluations_evaluation_result_id"), table_name="human_evaluations"
    )
    op.drop_table("human_evaluations")

    op.drop_index(op.f("ix_evaluation_results_user_id"), table_name="evaluation_results")
    op.drop_index(op.f("ix_evaluation_results_status"), table_name="evaluation_results")
    op.drop_index(op.f("ix_evaluation_results_method"), table_name="evaluation_results")
    op.drop_index(
        op.f("ix_evaluation_results_evaluation_run_id"), table_name="evaluation_results"
    )
    op.drop_index(
        op.f("ix_evaluation_results_evaluation_example_id"), table_name="evaluation_results"
    )
    op.drop_table("evaluation_results")

    op.drop_index(op.f("ix_evaluation_runs_user_id"), table_name="evaluation_runs")
    op.drop_index(op.f("ix_evaluation_runs_status"), table_name="evaluation_runs")
    op.drop_index(op.f("ix_evaluation_runs_evaluation_dataset_id"), table_name="evaluation_runs")
    op.drop_table("evaluation_runs")

    op.drop_index(op.f("ix_evaluation_examples_user_id"), table_name="evaluation_examples")
    op.drop_index(
        op.f("ix_evaluation_examples_evaluation_dataset_id"), table_name="evaluation_examples"
    )
    op.drop_index(op.f("ix_evaluation_examples_eligible"), table_name="evaluation_examples")
    op.drop_index(op.f("ix_evaluation_examples_content_hash"), table_name="evaluation_examples")
    op.drop_table("evaluation_examples")

    op.drop_index(op.f("ix_evaluation_datasets_user_id"), table_name="evaluation_datasets")
    op.drop_index(
        op.f("ix_evaluation_datasets_source_dataset_id"), table_name="evaluation_datasets"
    )
    op.drop_table("evaluation_datasets")
