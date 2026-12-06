"""Migrations: the session schema comes only from Alembic. The migrate script is safe on every
deploy. These run against the real Postgres at TEST_DATABASE_URL. The engine fixture starts each
test from the schema the migrations build. The "server" tests rebuild main's schema from the frozen
models in legacy_models.py: what the EC2 database holds today (create_all, no version table).

Synthetic persona "Noa" only.
"""

from __future__ import annotations

import shutil
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

import legacy_models as legacy
from app.agent.checkpoint import postgres_checkpointer
from app.db import SCHEMA, Base, include_in_autogenerate
from app.migrate import ALEMBIC_INI, BASELINE, MAIN_TABLES, UnknownSchemaState, migrate
from app.schema_snapshot import describe, read_only_transaction
from wingmate_common.migrations import migration_lock
from helpers import NOA_EMAIL

HEAD = "002_time_notice_and_premium"
MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"


def config_for(engine: Engine, script_location: Path | None = None) -> Config:
    config = Config(str(ALEMBIC_INI))
    if script_location is not None:
        config.set_main_option("script_location", str(script_location))
    config.attributes["engine"] = engine
    return config


def revisions(engine: Engine) -> list[str]:
    with engine.connect() as connection:
        return list(connection.scalars(text(f"SELECT version_num FROM {SCHEMA}.alembic_version")))


def columns(engine: Engine, table: str) -> set[str]:
    return {column["name"] for column in inspect(engine).get_columns(table, schema=SCHEMA)}


def tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names(schema=SCHEMA))


def reset(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))


def build_main_schema(engine: Engine) -> None:
    """The schema main's create_all makes: five tables, no version table."""
    reset(engine)
    with engine.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA {SCHEMA}"))
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector SCHEMA public"))
    legacy.Base.metadata.create_all(engine)


def differences(engine: Engine) -> list:
    with engine.connect() as connection:
        context = MigrationContext.configure(
            connection,
            opts={
                "include_schemas": True,
                "include_name": include_in_autogenerate,
                "version_table_schema": SCHEMA,
            },
        )
        return compare_metadata(context, Base.metadata)


def test_a_fresh_database_is_at_head_and_matches_the_models(engine: Engine):
    migrate(engine)  # the fixture already did; a second run must not change the answer

    assert revisions(engine) == [HEAD]
    assert differences(engine) == []  # the same check as `alembic check` in CI


def test_running_the_migrate_script_twice_changes_nothing(engine: Engine):
    before = sorted(columns(engine, "user"))

    migrate(engine)
    migrate(engine)

    assert revisions(engine) == [HEAD]
    assert sorted(columns(engine, "user")) == before


def test_an_existing_server_schema_is_stamped_at_the_baseline_and_keeps_its_rows(engine: Engine):
    build_main_schema(engine)
    user_id = uuid.uuid4()
    with Session(engine) as session:
        session.add(
            legacy.User(
                id=user_id,
                email=NOA_EMAIL,
                password_hash="synthetic-hash",
                birth_year=1995,
                consent_at=datetime(2026, 12, 1, tzinfo=UTC),
                terms_version="synthetic-v1",
                created_at=datetime(2026, 12, 1, tzinfo=UTC),
            )
        )
        session.commit()

    migrate(engine)  # stamps 001 (no CREATE TABLE runs, or it would fail), then runs 002

    assert revisions(engine) == [HEAD]
    assert {"is_premium"} <= columns(engine, "user")
    assert {"time_notice_shown"} <= columns(engine, "week")
    with engine.connect() as connection:
        row = connection.execute(
            text(f'SELECT id, email, is_premium FROM {SCHEMA}."user"')
        ).one()
    assert row.id == user_id
    assert row.email == NOA_EMAIL
    assert row.is_premium is False


def test_langgraphs_own_tables_do_not_stop_the_stamp_or_show_as_drift(engine: Engine):
    # On a server, LangGraph creates its tables in the session schema when the app starts. They are
    # not ours: they must not make a main-era schema look unknown, nor count as drift.
    build_main_schema(engine)
    with postgres_checkpointer(engine):
        pass  # setup() has created the checkpoint tables in the session schema
    assert {"checkpoints", "checkpoint_writes"} <= tables(engine)

    migrate(engine)

    assert revisions(engine) == [HEAD]
    with read_only_transaction(engine) as connection:
        described = describe(connection)
    assert set(described["tables"]) == MAIN_TABLES


def test_a_failing_migration_is_rolled_back_and_the_ones_before_it_stay(
    engine: Engine, tmp_path: Path
):
    # A copy of the migrations with one more revision that adds a column and then fails.
    script_dir = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS, script_dir, ignore=shutil.ignore_patterns("__pycache__"))
    (script_dir / "versions" / "003_fails.py").write_text(
        '''"""A revision that fails after a change: the change must be rolled back."""

from alembic import op
import sqlalchemy as sa

revision = "003_fails"
down_revision = "002_time_notice_and_premium"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("user", sa.Column("should_not_exist", sa.Boolean()), schema="session")
    raise RuntimeError("synthetic failure for the rollback test")


def downgrade() -> None:
    pass
''',
        encoding="utf-8",
    )
    reset(engine)

    with pytest.raises(RuntimeError, match="synthetic failure"):
        migrate(engine, config_for(engine, script_dir))

    assert revisions(engine) == [HEAD]  # 001 and 002 were applied and kept
    assert "should_not_exist" not in columns(engine, "user")  # 003 left nothing behind
    # The lock went back with the failed run: taking it now does not wait.
    taken = threading.Event()

    def take_the_lock() -> None:
        with migration_lock(engine):
            taken.set()

    taker = threading.Thread(target=take_the_lock)
    taker.start()
    taker.join(timeout=10)
    assert taken.is_set()


def test_a_run_waits_while_another_run_holds_the_lock(engine: Engine):
    errors: list[BaseException] = []

    def run() -> None:
        try:
            migrate(engine)
        except BaseException as exc:  # reported below, from the test's own thread
            errors.append(exc)

    with migration_lock(engine):
        waiting = threading.Thread(target=run)
        waiting.start()
        waiting.join(timeout=1.0)
        assert waiting.is_alive()  # it waits for the lock; it does not run beside the other run

    waiting.join(timeout=30)
    assert not waiting.is_alive()
    assert errors == []
    assert revisions(engine) == [HEAD]


def test_a_schema_with_some_but_not_all_of_main_tables_is_not_guessed_at(engine: Engine):
    reset(engine)
    with engine.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA {SCHEMA}"))
        connection.execute(text(f'CREATE TABLE {SCHEMA}."user" (id uuid PRIMARY KEY)'))

    with pytest.raises(UnknownSchemaState):
        migrate(engine)

    assert "alembic_version" not in tables(engine)  # nothing was stamped or changed


def test_downgrade_to_the_baseline_then_upgrade_again(engine: Engine):
    config = config_for(engine)
    assert {"is_premium"} <= columns(engine, "user")

    command.downgrade(config, BASELINE)
    assert "is_premium" not in columns(engine, "user")
    assert "time_notice_shown" not in columns(engine, "week")

    command.upgrade(config, "head")
    assert {"is_premium"} <= columns(engine, "user")
    assert revisions(engine) == [HEAD]
