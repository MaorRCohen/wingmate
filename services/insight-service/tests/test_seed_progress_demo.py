"""The progress demo seed: its rows, and what it writes. Synthetic data (persona Noa). The session
schema is a minimal stand-in here (the columns the seed writes), in the throwaway test database."""

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from wingmate_common.strengths import STRENGTHS

from scripts.seed_progress_demo import SEED_EMAIL, SEED_USER_ID, demo_rows, seed

VALID_STRENGTHS = {item.id for item in STRENGTHS}


@pytest.fixture
def session_schema(engine: Engine):
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS session CASCADE"))
        connection.execute(text("CREATE SCHEMA session"))
        connection.execute(
            text(
                'CREATE TABLE session."user" (id uuid PRIMARY KEY, email varchar(320) UNIQUE, '
                "password_hash text, birth_year int, consent_at timestamptz, "
                "terms_version varchar(32), is_synthetic boolean DEFAULT false, "
                "created_at timestamptz)"
            )
        )
        connection.execute(
            text(
                "CREATE TABLE session.week (id uuid PRIMARY KEY, user_id uuid, starts_on date, "
                "seconds_used int DEFAULT 0, closed_at timestamptz, "
                "time_notice_shown boolean DEFAULT false)"
            )
        )
        connection.execute(
            text(
                "CREATE TABLE session.part (id uuid PRIMARY KEY, week_id uuid, "
                "langgraph_thread_id varchar(64), started_at timestamptz, "
                "last_activity_at timestamptz, ended_at timestamptz, seconds int DEFAULT 0, "
                "status varchar(16) DEFAULT 'active', crisis_since timestamptz, "
                "careful_mode boolean DEFAULT false)"
            )
        )
    yield
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS session CASCADE"))


def count(engine: Engine, sql: str) -> int:
    with engine.connect() as connection:
        return connection.execute(text(sql)).scalar_one()


def test_the_demo_has_four_weeks_of_two_talks_and_a_task_each():
    weeks, talks, tasks = demo_rows()

    assert len(weeks) == 4
    assert len(talks) == 8
    assert len(tasks) == 4
    assert len({week["id"] for week in weeks}) == 4


def test_every_strength_in_the_demo_is_on_the_closed_list():
    _, talks, _ = demo_rows()

    assert {strength for talk in talks for strength, _ in talk.strengths} <= VALID_STRENGTHS


def test_the_demo_account_is_synthetic_on_the_reserved_test_domain():
    assert SEED_EMAIL.endswith(".test")


def test_seeding_writes_the_user_weeks_talks_summaries_and_tasks(engine, session_schema):
    seed(engine, reset=False)

    assert count(engine, f"SELECT count(*) FROM session.week WHERE user_id = '{SEED_USER_ID}'") == 4
    assert count(engine, "SELECT count(*) FROM session.part") == 8
    assert (
        count(engine, f"SELECT count(*) FROM insight.part_summary WHERE user_id = '{SEED_USER_ID}'")
        == 8
    )
    assert (
        count(engine, f"SELECT count(*) FROM insight.week_task WHERE user_id = '{SEED_USER_ID}'")
        == 4
    )
    assert count(engine, 'SELECT count(*) FROM session."user" WHERE is_synthetic') == 1


def test_running_again_without_reset_refuses(engine, session_schema):
    seed(engine, reset=False)

    with pytest.raises(SystemExit):
        seed(engine, reset=False)


def test_reset_replaces_the_rows_and_does_not_duplicate_them(engine, session_schema):
    seed(engine, reset=False)

    seed(engine, reset=True)

    assert (
        count(engine, f"SELECT count(*) FROM insight.part_summary WHERE user_id = '{SEED_USER_ID}'")
        == 8
    )
    assert count(engine, "SELECT count(*) FROM session.part") == 8


def test_an_account_that_is_not_synthetic_is_never_touched(engine, session_schema):
    with engine.begin() as connection:
        connection.execute(
            text(
                'INSERT INTO session."user" (id, email, password_hash, birth_year, consent_at, '
                "terms_version, is_synthetic, created_at) "
                "VALUES (:id, 'x@example.test', 'h', 1990, now(), 'v', false, now())"
            ),
            {"id": SEED_USER_ID},
        )

    with pytest.raises(SystemExit):
        seed(engine, reset=True)
