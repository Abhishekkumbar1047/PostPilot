"""Tests verifying Alembic configuration, PostgreSQL DDL generation, and migrations."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_alembic_offline_postgresql_sql_generation(capsys: pytest.CaptureFixture[str]) -> None:
    """Alembic offline mode generates valid PostgreSQL DDL for all 7 tables."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option(
        "sqlalchemy.url",
        "postgresql+psycopg2://user:pass@localhost:5432/postpilot",
    )

    command.upgrade(cfg, "head", sql=True)
    sql_text = capsys.readouterr().out

    for table_name in (
        "persona_profiles",
        "exemplar_posts",
        "comparison_sessions",
        "generation_runs",
        "generated_posts",
        "retrieval_logs",
        "evaluation_feedback",
        "users",
        "refresh_token_sessions",
        "datasets",
        "dataset_records",
        "dataset_indexes",
        "fine_tuning_jobs",
        "fine_tuned_adapters",
        "evaluation_datasets",
        "evaluation_examples",
        "evaluation_runs",
        "evaluation_results",
        "human_evaluations",
        "user_activities",
    ):
        assert f"CREATE TABLE {table_name}" in sql_text

    assert "JSONB" in sql_text
    assert "fk_comparison_sessions_winning_post_id" in sql_text
    assert "fk_persona_profiles_user_id_users" in sql_text
    assert "fk_comparison_sessions_user_id_users" in sql_text
    assert "fk_refresh_token_sessions_user_id_users" in sql_text


def test_alembic_upgrade_check_and_downgrade(tmp_path: Path) -> None:
    """Alembic upgrade head, schema drift check, and downgrade base succeed cleanly."""
    db_file = tmp_path / "alembic_test.db"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")

    command.upgrade(cfg, "head")
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    tables = set(inspect(engine).get_table_names())
    engine.dispose()

    expected_tables = {
        "alembic_version",
        "persona_profiles",
        "exemplar_posts",
        "comparison_sessions",
        "generation_runs",
        "generated_posts",
        "retrieval_logs",
        "evaluation_feedback",
        "users",
        "refresh_token_sessions",
        "datasets",
        "dataset_records",
        "dataset_indexes",
        "fine_tuning_jobs",
        "fine_tuned_adapters",
        "evaluation_datasets",
        "evaluation_examples",
        "evaluation_runs",
        "evaluation_results",
        "human_evaluations",
        "user_activities",
    }
    assert expected_tables.issubset(tables)

    # Confirm ORM Base.metadata has zero un-migrated drift against the upgraded DB
    command.check(cfg)

    command.downgrade(cfg, "base")
    engine_after = create_engine(f"sqlite:///{db_file.as_posix()}")
    remaining = set(inspect(engine_after).get_table_names())
    engine_after.dispose()
    assert remaining == {"alembic_version"}
