"""The progress demo seed: its rows, and what it writes. Synthetic data (persona Noa).

The session schema is built by session-service's own migrations, as on the server, so a column
the seed leaves out fails here too (a NOT NULL column with no default)."""

import json
import uuid
from datetime import UTC, datetime, time, timedelta
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.engine import Engine
from wingmate_common.strengths import STRENGTHS

from scripts.seed_progress_demo import (
    FIRST_WEEK_STARTS,
    SEED_EMAIL,
    SEED_USER_ID,
    WEEKS,
    demo_memories,
    demo_rows,
    email_is_demo_address,
    parse_args,
    seed,
)

VALID_STRENGTHS = {item.id for item in STRENGTHS}
# An existing test account, made by the test itself (the persona is Noa).
ACCOUNT_ID = uuid.UUID("00000000-0000-4000-8000-00000000a001")
ACCOUNT_EMAIL = "noa.attached@example.com"
WEEK_BUDGET_SECONDS = 3000  # 50 minutes a week, as session-service counts it
SESSION_MIGRATIONS = Path(__file__).resolve().parents[2] / "session-service" / "migrations"


def build_session_schema(engine: Engine) -> None:
    """Runs session-service's revision files, oldest first, on the test database.

    Only the revision files run, not its env.py: that file imports session-service's app package,
    which cannot sit beside this service's app in one test process. The revisions need nothing but
    alembic, so they build the same tables.
    """
    script = ScriptDirectory(str(SESSION_MIGRATIONS))
    revisions = list(reversed(list(script.walk_revisions())))
    with engine.begin() as connection:
        connection.execute(text("CREATE SCHEMA session"))
        with Operations.context(MigrationContext.configure(connection)):
            for revision in revisions:
                revision.module.upgrade()


@pytest.fixture
def session_schema(engine: Engine):
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS session CASCADE"))
    build_session_schema(engine)
    build_memory_store(engine)
    yield
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS session CASCADE"))


def build_memory_store(engine: Engine) -> None:
    """The two tables LangGraph's PostgresStore keeps in the session schema, with the columns the
    seed and the memory page use. The app makes them at start; this test has no app running."""
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE session.store (prefix text NOT NULL, key text NOT NULL, "
                "value jsonb NOT NULL, created_at timestamptz DEFAULT CURRENT_TIMESTAMP, "
                "updated_at timestamptz DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (prefix, key))"
            )
        )
        connection.execute(
            text(
                "CREATE TABLE session.store_vectors (prefix text NOT NULL, key text NOT NULL, "
                "field_name text NOT NULL, PRIMARY KEY (prefix, key, field_name))"
            )
        )


def count(engine: Engine, sql: str) -> int:
    with engine.connect() as connection:
        return connection.execute(text(sql)).scalar_one()


def week_totals(engine: Engine, user_id: uuid.UUID) -> list[tuple[int, int]]:
    """Each of the user's weeks as (seconds_used, the sum of its parts' seconds)."""
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT w.seconds_used, coalesce(sum(p.seconds), 0) FROM session.week w "
                "LEFT JOIN session.part p ON p.week_id = w.id "
                "WHERE w.user_id = :user GROUP BY w.id, w.seconds_used"
            ),
            {"user": user_id},
        ).all()
    return [(used, parts) for used, parts in rows]


def check_week_totals(engine: Engine, user_id: uuid.UUID) -> None:
    """Four weeks, each within the weekly budget, each with seconds_used = the sum of its parts."""
    totals = week_totals(engine, user_id)
    assert len(totals) == 4
    for used, parts in totals:
        assert used == parts
        assert used <= WEEK_BUDGET_SECONDS


def test_the_demo_has_four_weeks_of_two_talks_and_a_task_each():
    weeks, talks, tasks = demo_rows()

    assert len(weeks) == 4
    assert len(talks) == 8
    assert len(tasks) == 4
    assert len({week["id"] for week in weeks}) == 4


def test_every_strength_in_the_demo_is_on_the_closed_list():
    _, talks, _ = demo_rows()

    assert {strength for talk in talks for strength, _ in talk.strengths} <= VALID_STRENGTHS


def test_the_demo_memories_mix_the_three_sources():
    sources = {memory.source for memory in demo_memories()}

    assert sources == {"from you", "from a conversation", "edited by you"}


def test_there_are_five_or_six_demo_memories_spread_over_the_four_weeks():
    memories = demo_memories()
    start = datetime.combine(FIRST_WEEK_STARTS, time(0), tzinfo=UTC)
    weeks_used = {(memory.created_at - start).days // 7 for memory in memories}

    assert 5 <= len(memories) <= 6
    assert weeks_used == set(range(WEEKS))
    for memory in memories:
        assert start <= memory.created_at <= memory.updated_at < start + timedelta(days=7 * WEEKS)


def test_each_demo_memory_is_a_short_hebrew_line_of_the_app_kinds_without_a_final_period():
    for memory in demo_memories():
        assert memory.kind in {"fact", "goal", "preference", "feeling"}
        assert 0 < len(memory.text) <= 500
        assert not memory.text.endswith(".")
        assert any("\u0590" <= char <= "\u05ff" for char in memory.text)


def test_an_edited_demo_memory_was_corrected_after_it_was_first_written():
    edited = [memory for memory in demo_memories() if memory.source == "edited by you"]

    assert edited
    assert all(memory.updated_at > memory.created_at for memory in edited)


def test_demo_memory_keys_are_distinct_and_depend_on_the_owner():
    keys = [memory.key for memory in demo_memories()]
    other_owner = uuid.UUID("00000000-0000-4000-8000-00000000a001")

    assert len(set(keys)) == len(keys)
    assert {memory.key for memory in demo_memories(other_owner)}.isdisjoint(keys)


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


def store_texts(engine: Engine, owner: uuid.UUID) -> list[str]:
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT value->>'text' FROM session.store WHERE prefix = :prefix"),
            {"prefix": f"memories.{owner}"},
        ).all()
    return [row[0] for row in rows]


def test_seeding_writes_the_demo_memories_to_the_memory_store(engine, session_schema):
    seed(engine, reset=False)

    assert sorted(store_texts(engine, SEED_USER_ID)) == sorted(m.text for m in demo_memories())


def test_reset_replaces_only_the_demo_memories_and_keeps_the_accounts_own(engine, session_schema):
    add_account(engine)
    own = {
        "kind": "fact",
        "text": "הזיכרון של החשבון עצמו",
        "source": "from you",
        "created_at": "2026-11-20T10:00:00+00:00",
        "updated_at": "2026-11-20T10:00:00+00:00",
    }
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO session.store (prefix, key, value) "
                "VALUES (:prefix, 'own-memory-key', CAST(:value AS jsonb))"
            ),
            {"prefix": f"memories.{ACCOUNT_ID}", "value": json.dumps(own)},
        )
    seed(engine, reset=False, email=ACCOUNT_EMAIL)

    seed(engine, reset=True, email=ACCOUNT_EMAIL)

    texts = store_texts(engine, ACCOUNT_ID)
    assert len(texts) == len(demo_memories(ACCOUNT_ID)) + 1
    assert "הזיכרון של החשבון עצמו" in texts


def test_each_demo_talk_is_twenty_minutes_long_in_seconds(engine, session_schema):
    seed(engine, reset=False)

    assert (
        count(
            engine,
            "SELECT count(*) FROM session.part "
            "WHERE seconds = 1200 AND last_activity_at - started_at = interval '20 minutes'",
        )
        == 8
    )


def test_the_seed_weeks_are_within_the_budget_and_add_up(engine, session_schema):
    seed(engine, reset=False)

    check_week_totals(engine, SEED_USER_ID)


def test_the_email_seed_weeks_are_within_the_budget_and_add_up(engine, session_schema):
    add_account(engine)

    seed(engine, reset=False, email=ACCOUNT_EMAIL)

    check_week_totals(engine, ACCOUNT_ID)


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


def add_account(engine: Engine, email: str = ACCOUNT_EMAIL) -> None:
    """An existing account the way the app makes one: not synthetic, with a password it can use."""
    with engine.begin() as connection:
        connection.execute(
            text(
                'INSERT INTO session."user" (id, email, password_hash, birth_year, consent_at, '
                "terms_version, is_synthetic, created_at) "
                "VALUES (:id, :email, 'argon2-hash-placeholder', 1995, now(), 'v', false, now())"
            ),
            {"id": ACCOUNT_ID, "email": email},
        )


def refuse(engine: Engine, email: str) -> None:
    with pytest.raises(SystemExit):
        seed(engine, reset=False, email=email)


@pytest.mark.parametrize(
    "address",
    ["noa@example.com", "Noa@Example.COM", "noa@clinic.test", "noa.demo@example.test"],
)
def test_an_example_or_test_address_is_a_demo_address(address):
    assert email_is_demo_address(address)


@pytest.mark.parametrize(
    "address",
    [
        "noa@mail.invalid",
        "noa@example.com.evil.org",
        "noa@example.co",
        "noa@example.testing",
        "@example.com",
    ],
)
def test_any_other_address_is_not_a_demo_address(address):
    assert not email_is_demo_address(address)


def test_the_email_flag_names_the_account():
    assert parse_args(["--email", ACCOUNT_EMAIL]).email == ACCOUNT_EMAIL


def test_without_the_email_flag_the_demo_user_is_the_target():
    assert parse_args([]).email is None


def test_the_reset_flag_is_still_read_with_the_email_flag():
    assert parse_args(["--email", ACCOUNT_EMAIL, "--reset"]).reset is True


def test_the_demo_ids_depend_on_the_account_so_two_accounts_can_hold_the_demo():
    assert demo_rows(owner=ACCOUNT_ID)[0][0]["id"] != demo_rows()[0][0]["id"]


def test_attaching_writes_four_weeks_to_the_existing_account(engine, session_schema):
    add_account(engine)

    seed(engine, reset=False, email=ACCOUNT_EMAIL)

    assert count(engine, f"SELECT count(*) FROM session.week WHERE user_id = '{ACCOUNT_ID}'") == 4


def test_attaching_adds_the_summaries_to_the_account(engine, session_schema):
    add_account(engine)

    seed(engine, reset=False, email=ACCOUNT_EMAIL)

    assert (
        count(engine, f"SELECT count(*) FROM insight.part_summary WHERE user_id = '{ACCOUNT_ID}'")
        == 8
    )


def test_attaching_adds_the_tasks_to_the_account(engine, session_schema):
    add_account(engine)

    seed(engine, reset=False, email=ACCOUNT_EMAIL)

    assert (
        count(engine, f"SELECT count(*) FROM insight.week_task WHERE user_id = '{ACCOUNT_ID}'")
        == 4
    )


def test_attaching_creates_no_user(engine, session_schema):
    add_account(engine)

    seed(engine, reset=False, email=ACCOUNT_EMAIL)

    assert count(engine, 'SELECT count(*) FROM session."user"') == 1


def test_attaching_leaves_the_accounts_own_week_alone(engine, session_schema):
    add_account(engine)
    own_week = uuid.UUID("00000000-0000-4000-8000-00000000a0a0")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO session.week (id, user_id, starts_on, seconds_used) "
                "VALUES (:id, :user, '2026-12-07', 600)"
            ),
            {"id": own_week, "user": ACCOUNT_ID},
        )

    seed(engine, reset=True, email=ACCOUNT_EMAIL)

    assert count(engine, f"SELECT count(*) FROM session.week WHERE id = '{own_week}'") == 1


def test_an_address_outside_the_demo_domains_writes_nothing(engine, session_schema):
    add_account(engine, email="noa@mail.invalid")

    refuse(engine, "noa@mail.invalid")

    assert count(engine, "SELECT count(*) FROM session.week") == 0


def test_an_address_with_no_account_is_refused(engine, session_schema):
    add_account(engine)

    refuse(engine, "noa.missing@example.com")

    assert count(engine, "SELECT count(*) FROM session.week") == 0


def test_attaching_again_without_reset_refuses(engine, session_schema):
    add_account(engine)
    seed(engine, reset=False, email=ACCOUNT_EMAIL)

    refuse(engine, ACCOUNT_EMAIL)

    assert count(engine, "SELECT count(*) FROM session.week") == 4


def test_attaching_with_reset_replaces_the_demo_rows(engine, session_schema):
    add_account(engine)
    seed(engine, reset=False, email=ACCOUNT_EMAIL)

    seed(engine, reset=True, email=ACCOUNT_EMAIL)

    assert count(engine, "SELECT count(*) FROM session.part") == 8


def test_a_week_already_on_a_demo_date_is_refused_with_the_reason(engine, session_schema):
    add_account(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO session.week (id, user_id, starts_on, seconds_used) "
                "VALUES (:id, :user, :starts, 0)"
            ),
            {"id": uuid.uuid4(), "user": ACCOUNT_ID, "starts": FIRST_WEEK_STARTS},
        )

    with pytest.raises(SystemExit, match="demo dates"):
        seed(engine, reset=False, email=ACCOUNT_EMAIL)
