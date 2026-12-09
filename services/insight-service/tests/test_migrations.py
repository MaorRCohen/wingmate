"""Migrations: the schema comes only from Alembic.

Runs against the real Postgres at TEST_DATABASE_URL. The engine fixture starts each test from a
schema built by `migrate`.
"""

from __future__ import annotations

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app.db import SCHEMA, Base, include_in_autogenerate
from app.migrate import ALEMBIC_INI, main, migrate
from wingmate_common.migrations import (
    UnknownSchemaState,
    alembic_config as shared_alembic_config,
    recorded_revisions,
    schema_differences,
)

HEAD = "005_strengths_and_progress_html"


def alembic_config(engine: Engine):
    return shared_alembic_config(ALEMBIC_INI, engine)


def revisions(engine: Engine) -> list[str]:
    return recorded_revisions(engine, SCHEMA)


def differences(engine: Engine) -> list:
    return schema_differences(
        engine, Base.metadata, schema=SCHEMA, include_name=include_in_autogenerate
    )


def tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names(schema=SCHEMA))


def start_with_a_stray_table(engine: Engine) -> None:
    """The insight schema with one table and no version table: a state migrate refuses."""
    with engine.begin() as connection:
        connection.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
        connection.execute(text(f"CREATE SCHEMA {SCHEMA}"))
        connection.execute(text(f"CREATE TABLE {SCHEMA}.part_summary (id integer)"))


def test_a_fresh_database_is_at_head_and_matches_the_models(engine: Engine):
    assert revisions(engine) == [HEAD]
    assert differences(engine) == []


def test_running_the_migrate_script_again_changes_nothing(engine: Engine):
    migrate(engine)
    migrate(engine)

    assert revisions(engine) == [HEAD]  # one version row, not one per run
    assert differences(engine) == []


def test_downgrade_to_base_then_upgrade_again(engine: Engine):
    command.downgrade(alembic_config(engine), "base")
    assert tables(engine) == {"alembic_version"}

    migrate(engine)

    assert revisions(engine) == [HEAD]
    assert differences(engine) == []


def test_a_schema_with_tables_and_no_version_table_is_not_guessed_at(engine: Engine):
    start_with_a_stray_table(engine)

    with pytest.raises(UnknownSchemaState):
        migrate(engine)

    assert "alembic_version" not in tables(engine)


def test_the_migrate_script_exits_0_when_the_schema_is_current(
    engine: Engine, database_url: str, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("DATABASE_URL", database_url)

    assert main() == 0


def test_the_migrate_script_exits_1_when_it_cannot_migrate(
    engine: Engine, database_url: str, monkeypatch: pytest.MonkeyPatch
):
    start_with_a_stray_table(engine)
    monkeypatch.setenv("DATABASE_URL", database_url)

    assert main() == 1
