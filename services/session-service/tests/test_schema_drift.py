"""The drift check (scripts/schema_drift.py): the live session schema against 001_baseline.

The script runs as a subprocess, as it does on the server, with DATABASE_URL set. Synthetic data
only (persona "Noa").
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError

from app.db import SCHEMA
from app.migrate import BASELINE
from app.schema_snapshot import SNAPSHOT_PATH, describe, read_only_transaction
from test_migrations import build_main_schema, config_for, reset

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "schema_drift.py"


def run_drift(database_url: str | None) -> subprocess.CompletedProcess:
    env = {key: value for key, value in os.environ.items() if key != "DATABASE_URL"}
    if database_url is not None:
        env["DATABASE_URL"] = database_url
    return subprocess.run(
        [sys.executable, str(SCRIPT)], capture_output=True, text=True, env=env, timeout=120
    )


def alter(engine: Engine, statement: str) -> None:
    with engine.begin() as connection:
        connection.execute(text(statement))


def test_the_baseline_snapshot_is_exactly_what_001_creates(engine: Engine):
    reset(engine)
    command.upgrade(config_for(engine), BASELINE)

    with read_only_transaction(engine) as connection:
        live = describe(connection)

    assert live == json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))


def test_a_head_schema_differs_only_by_what_the_later_revisions_add_and_passes(
    engine: Engine, database_url: str
):
    result = run_drift(database_url)  # the fixture migrated to head

    assert result.returncode == 0, result.stdout + result.stderr
    assert "covered by a revision: extra column user.is_premium" in result.stdout
    assert "covered by a revision: extra column week.time_notice_shown" in result.stdout
    assert "covered by a revision: extra column user.reminder_consent" in result.stdout
    assert "covered by a revision: extra column user.address_form" in result.stdout
    assert "covered by a revision: extra column user.theme" in result.stdout
    assert "covered by a revision: extra column user.avatar" in result.stdout
    assert "NOT covered" not in result.stdout


def test_a_server_stopped_at_the_baseline_passes(engine: Engine, database_url: str):
    reset(engine)
    command.upgrade(config_for(engine), BASELINE)

    result = run_drift(database_url)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Session schema revision: 001_baseline" in result.stdout
    assert "No difference from 001_baseline." in result.stdout


def test_main_s_own_schema_with_no_version_table_passes(engine: Engine, database_url: str):
    # The EC2 server today: main's create_all, no version table. It must match the baseline exactly.
    build_main_schema(engine)

    result = run_drift(database_url)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Session schema revision: none (no version table)" in result.stdout
    assert "No difference from 001_baseline." in result.stdout


def test_a_column_outside_the_revisions_is_drift(engine: Engine, database_url: str):
    alter(engine, f'ALTER TABLE {SCHEMA}."user" ADD COLUMN nickname text')

    result = run_drift(database_url)

    assert result.returncode == 1
    assert "NOT covered by a revision: extra column user.nickname" in result.stdout


def test_a_changed_type_is_drift(engine: Engine, database_url: str):
    alter(engine, f'ALTER TABLE {SCHEMA}."user" ALTER COLUMN email TYPE text')

    result = run_drift(database_url)

    assert result.returncode == 1
    assert "NOT covered by a revision: column user.email changed" in result.stdout


def test_a_changed_nullability_is_drift(engine: Engine, database_url: str):
    alter(engine, f'ALTER TABLE {SCHEMA}."user" ALTER COLUMN password_hash DROP NOT NULL')

    result = run_drift(database_url)

    assert result.returncode == 1
    assert "column user.password_hash changed" in result.stdout


def test_a_missing_index_is_drift(engine: Engine, database_url: str):
    alter(engine, f"DROP INDEX {SCHEMA}.ix_session_week_user_id")

    result = run_drift(database_url)

    assert result.returncode == 1
    assert "NOT covered by a revision: missing index ix_session_week_user_id" in result.stdout


def test_without_a_database_url_the_check_does_not_run(engine: Engine):
    result = run_drift(None)

    assert result.returncode == 2
    assert "could not read the session schema" in result.stderr


def test_the_check_is_read_only(engine: Engine):
    with read_only_transaction(engine) as connection:
        with pytest.raises(DBAPIError):
            connection.execute(text(f"CREATE TABLE {SCHEMA}.should_not_exist (id integer)"))

    assert "should_not_exist" not in inspect(engine).get_table_names(schema=SCHEMA)
