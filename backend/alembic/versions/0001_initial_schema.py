"""Initial PostgreSQL schema for PostPilot AI.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-15 22:45:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_JSONB_COMPAT = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    """Create all initial PostPilot tables, indexes, and constraints."""
    op.create_table(
        "persona_profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("role_title", sa.String(length=150), nullable=False),
        sa.Column("industry", sa.String(length=150), nullable=False),
        sa.Column("tone_tags", _JSONB_COMPAT, nullable=False),
        sa.Column("hook_style", sa.String(length=100), nullable=False),
        sa.Column("formatting_rules", _JSONB_COMPAT, nullable=False),
        sa.Column("sample_voice_notes", sa.Text(), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_persona_profiles")),
    )
    op.create_index(
        op.f("ix_persona_profiles_is_default"),
        "persona_profiles",
        ["is_default"],
        unique=False,
    )
    op.create_index(
        op.f("ix_persona_profiles_name"),
        "persona_profiles",
        ["name"],
        unique=True,
    )

    op.create_table(
        "exemplar_posts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("persona_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("source_type", sa.String(length=50), nullable=False),
        sa.Column("dataset_name", sa.String(length=120), nullable=False),
        sa.Column("post_format", sa.String(length=64), nullable=False),
        sa.Column("topic_category", sa.String(length=120), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("word_count", sa.Integer(), nullable=False),
        sa.Column("faiss_vector_id", sa.Integer(), nullable=True),
        sa.Column("metadata_json", _JSONB_COMPAT, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["persona_id"],
            ["persona_profiles.id"],
            name=op.f("fk_exemplar_posts_persona_id_persona_profiles"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exemplar_posts")),
    )
    op.create_index(
        op.f("ix_exemplar_posts_faiss_vector_id"),
        "exemplar_posts",
        ["faiss_vector_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_exemplar_posts_persona_id"),
        "exemplar_posts",
        ["persona_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_exemplar_posts_post_format"),
        "exemplar_posts",
        ["post_format"],
        unique=False,
    )
    op.create_index(
        op.f("ix_exemplar_posts_topic_category"),
        "exemplar_posts",
        ["topic_category"],
        unique=False,
    )

    op.create_table(
        "comparison_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("persona_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("topic", sa.String(length=500), nullable=False),
        sa.Column("key_points", _JSONB_COMPAT, nullable=False),
        sa.Column("post_format", sa.String(length=64), nullable=False),
        sa.Column("target_length", sa.String(length=32), nullable=False),
        sa.Column("winning_post_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["persona_id"],
            ["persona_profiles.id"],
            name=op.f("fk_comparison_sessions_persona_id_persona_profiles"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_comparison_sessions")),
    )
    op.create_index(
        op.f("ix_comparison_sessions_persona_id"),
        "comparison_sessions",
        ["persona_id"],
        unique=False,
    )

    op.create_table(
        "generation_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("comparison_session_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("persona_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("strategy", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model_name", sa.String(length=150), nullable=False),
        sa.Column("adapter_version", sa.String(length=120), nullable=True),
        sa.Column("prompt_template_version", sa.String(length=64), nullable=False),
        sa.Column("final_prompt", sa.Text(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["comparison_session_id"],
            ["comparison_sessions.id"],
            name=op.f("fk_generation_runs_comparison_session_id_comparison_sessions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["persona_id"],
            ["persona_profiles.id"],
            name=op.f("fk_generation_runs_persona_id_persona_profiles"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_generation_runs")),
    )
    op.create_index(
        op.f("ix_generation_runs_comparison_session_id"),
        "generation_runs",
        ["comparison_session_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_generation_runs_model_name"),
        "generation_runs",
        ["model_name"],
        unique=False,
    )
    op.create_index(
        op.f("ix_generation_runs_persona_id"),
        "generation_runs",
        ["persona_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_generation_runs_strategy"),
        "generation_runs",
        ["strategy"],
        unique=False,
    )

    op.create_table(
        "generated_posts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("generation_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("edited_content", sa.Text(), nullable=True),
        sa.Column("word_count", sa.Integer(), nullable=False),
        sa.Column("char_count", sa.Integer(), nullable=False),
        sa.Column("has_hook", sa.Boolean(), nullable=False),
        sa.Column("has_cta", sa.Boolean(), nullable=False),
        sa.Column("hashtag_count", sa.Integer(), nullable=False),
        sa.Column("readability_score", sa.Float(), nullable=True),
        sa.Column("is_saved", sa.Boolean(), nullable=False),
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
            ["generation_run_id"],
            ["generation_runs.id"],
            name=op.f("fk_generated_posts_generation_run_id_generation_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_generated_posts")),
        sa.UniqueConstraint(
            "generation_run_id", name=op.f("uq_generated_posts_generation_run_id")
        ),
    )
    op.create_index(
        op.f("ix_generated_posts_is_saved"),
        "generated_posts",
        ["is_saved"],
        unique=False,
    )

    # Add deferred circular FK from comparison_sessions.winning_post_id -> generated_posts.id
    with op.batch_alter_table("comparison_sessions") as batch_op:
        batch_op.create_foreign_key(
            "fk_comparison_sessions_winning_post_id",
            "generated_posts",
            ["winning_post_id"],
            ["id"],
            ondelete="SET NULL",
        )

    op.create_table(
        "retrieval_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("generation_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("exemplar_post_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("rank_position", sa.Integer(), nullable=False),
        sa.Column("similarity_score", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(
            ["exemplar_post_id"],
            ["exemplar_posts.id"],
            name=op.f("fk_retrieval_logs_exemplar_post_id_exemplar_posts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["generation_run_id"],
            ["generation_runs.id"],
            name=op.f("fk_retrieval_logs_generation_run_id_generation_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retrieval_logs")),
        sa.UniqueConstraint("generation_run_id", "rank_position", name="uq_retrieval_run_rank"),
    )
    op.create_index(
        op.f("ix_retrieval_logs_exemplar_post_id"),
        "retrieval_logs",
        ["exemplar_post_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_retrieval_logs_generation_run_id"),
        "retrieval_logs",
        ["generation_run_id"],
        unique=False,
    )

    op.create_table(
        "evaluation_feedback",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("generated_post_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("comparison_session_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("overall_rating", sa.Integer(), nullable=False),
        sa.Column("hook_quality", sa.Integer(), nullable=False),
        sa.Column("tone_alignment", sa.Integer(), nullable=False),
        sa.Column("naturalness", sa.Integer(), nullable=False),
        sa.Column("is_preferred_winner", sa.Boolean(), nullable=False),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "overall_rating BETWEEN 1 AND 5",
            name=op.f("ck_evaluation_feedback_overall_rating_range"),
        ),
        sa.CheckConstraint(
            "hook_quality BETWEEN 1 AND 5",
            name=op.f("ck_evaluation_feedback_hook_quality_range"),
        ),
        sa.CheckConstraint(
            "tone_alignment BETWEEN 1 AND 5",
            name=op.f("ck_evaluation_feedback_tone_alignment_range"),
        ),
        sa.CheckConstraint(
            "naturalness BETWEEN 1 AND 5",
            name=op.f("ck_evaluation_feedback_naturalness_range"),
        ),
        sa.ForeignKeyConstraint(
            ["comparison_session_id"],
            ["comparison_sessions.id"],
            name=op.f("fk_evaluation_feedback_comparison_session_id_comparison_sessions"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["generated_post_id"],
            ["generated_posts.id"],
            name=op.f("fk_evaluation_feedback_generated_post_id_generated_posts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_feedback")),
    )
    op.create_index(
        op.f("ix_evaluation_feedback_comparison_session_id"),
        "evaluation_feedback",
        ["comparison_session_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evaluation_feedback_generated_post_id"),
        "evaluation_feedback",
        ["generated_post_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop all PostPilot tables in reverse dependency order."""
    op.drop_index(
        op.f("ix_evaluation_feedback_generated_post_id"), table_name="evaluation_feedback"
    )
    op.drop_index(
        op.f("ix_evaluation_feedback_comparison_session_id"), table_name="evaluation_feedback"
    )
    op.drop_table("evaluation_feedback")

    op.drop_index(op.f("ix_retrieval_logs_generation_run_id"), table_name="retrieval_logs")
    op.drop_index(op.f("ix_retrieval_logs_exemplar_post_id"), table_name="retrieval_logs")
    op.drop_table("retrieval_logs")

    with op.batch_alter_table("comparison_sessions") as batch_op:
        batch_op.drop_constraint("fk_comparison_sessions_winning_post_id", type_="foreignkey")

    op.drop_index(op.f("ix_generated_posts_is_saved"), table_name="generated_posts")
    op.drop_table("generated_posts")

    op.drop_index(op.f("ix_generation_runs_strategy"), table_name="generation_runs")
    op.drop_index(op.f("ix_generation_runs_persona_id"), table_name="generation_runs")
    op.drop_index(op.f("ix_generation_runs_model_name"), table_name="generation_runs")
    op.drop_index(op.f("ix_generation_runs_comparison_session_id"), table_name="generation_runs")
    op.drop_table("generation_runs")

    op.drop_index(op.f("ix_comparison_sessions_persona_id"), table_name="comparison_sessions")
    op.drop_table("comparison_sessions")

    op.drop_index(op.f("ix_exemplar_posts_topic_category"), table_name="exemplar_posts")
    op.drop_index(op.f("ix_exemplar_posts_post_format"), table_name="exemplar_posts")
    op.drop_index(op.f("ix_exemplar_posts_persona_id"), table_name="exemplar_posts")
    op.drop_index(op.f("ix_exemplar_posts_faiss_vector_id"), table_name="exemplar_posts")
    op.drop_table("exemplar_posts")

    op.drop_index(op.f("ix_persona_profiles_name"), table_name="persona_profiles")
    op.drop_index(op.f("ix_persona_profiles_is_default"), table_name="persona_profiles")
    op.drop_table("persona_profiles")
