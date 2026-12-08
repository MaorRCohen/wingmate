"""Migrations: the session schema comes only from Alembic. The migrate script is safe on every
deploy. These run against the real Postgres at TEST_DATABASE_URL. The engine fixture starts each
test from the schema the migrations build. The "server" tests build main's schema the way the server
has it: the real 001 migration, with the version table dropped, because the server has none.

Synthetic persona "Noa" only.
"""

from __future__ import annotations

import shutil
import threading
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app.agent.checkpoint import postgres_checkpointer
from app.db import SCHEMA, Base, include_in_autogenerate
from app.migrate import ALEMBIC_INI, BASELINE, MAIN_TABLES, migrate
from app.schema_snapshot import describe, read_only_transaction
from helpers import NOA_EMAIL
from wingmate_common.migrations import (
    VERSION_TABLE,
    UnknownSchemaState,
    alembic_config,
    migration_lock,
    recorded_revisions,
    schema_differences,
)

HEAD = "005_display_name_and_onboarding"
MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"


def config_for(engine: Engine, script_location: Path | None = None) -> Config:
    location = None if script_location is None else str(script_location)
    return alembic_config(ALEMBIC_INI, engine, location)


def revisions(engine: Engine) -> list[str]:
    return recorded_revisions(engine, SCHEMA)


def columns(engine: Engine, table: str) -> set[str]:
    return {column["name"] for column in inspect(engine).get_columns(table, schema=SCHEMA)}


def tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names(schema=SCHEMA))


def reset(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))


def build_main_schema(engine: Engine) -> None:
    """The schema the server has: main's five tables and no version table. The real 001 migration
    builds the tables; the version table it records is dropped, because the server has none."""
    reset(engine)
    command.upgrade(config_for(engine), BASELINE)
    with engine.begin() as connection:
        connection.execute(text(f"DROP TABLE {SCHEMA}.{VERSION_TABLE}"))


def differences(engine: Engine) -> list:
    return schema_differences(
        engine, Base.metadata, schema=SCHEMA, include_name=include_in_autogenerate
    )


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
    with engine.begin() as connection:
        connection.execute(
            text(
                f'INSERT INTO {SCHEMA}."user" (id, email, password_hash, birth_year, consent_at, '
                "terms_version, created_at) VALUES (:id, :email, 'synthetic-hash', 1995, now(), "
                "'synthetic-v1', now())"
            ),
            {"id": user_id, "email": NOA_EMAIL},
        )

    migrate(engine)  # stamps 001 (no CREATE TABLE runs, or it would fail), then runs 002 to 005

    assert revisions(engine) == [HEAD]
    assert {"is_premium"} <= columns(engine, "user")
    assert {"time_notice_shown"} <= columns(engine, "week")
    assert {"reminder_consent"} <= columns(engine, "user")
    assert {"address_form", "theme", "avatar"} <= columns(engine, "user")
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT id, email, is_premium, reminder_consent, address_form, theme, avatar "
                f'FROM {SCHEMA}."user"'
            )
        ).one()
    assert row.id == user_id
    assert row.email == NOA_EMAIL
    assert row.is_premium is False
    assert row.reminder_consent is False  # an existing account has not ticked the email box
    # An existing account keeps the defaults: polite plural, the aurora world, the orb avatar.
    assert (row.address_form, row.theme, row.avatar) == ("p", "aurora", "orb")


def test_a_new_row_gets_the_ui_preference_defaults_when_none_are_given(engine: Engine):
    # The column defaults, not the app, fill them in: a row written without them is still valid.
    with engine.begin() as connection:
        connection.execute(
            text(
                f'INSERT INTO {SCHEMA}."user" (id, email, password_hash, birth_year, consent_at, '
                "terms_version, created_at) VALUES (:id, :email, 'synthetic-hash', 1995, now(), "
                "'synthetic-v1', now())"
            ),
            {"id": uuid.uuid4(), "email": NOA_EMAIL},
        )
    with engine.connect() as connection:
        row = connection.execute(
            text(f'SELECT address_form, theme, avatar FROM {SCHEMA}."user"')
        ).one()
    assert (row.address_form, row.theme, row.avatar) == ("p", "aurora", "orb")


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
    (script_dir / "versions" / "006_fails.py").write_text(
        '''"""A revision that fails after a change: the change must be rolled back."""

from alembic import op
import sqlalchemy as sa

revision = "006_fails"
down_revision = "005_display_name_and_onboarding"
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

    assert revisions(engine) == [HEAD]  # 001 to 005 were applied and kept
    assert "should_not_exist" not in columns(engine, "user")  # 005 left nothing behind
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
