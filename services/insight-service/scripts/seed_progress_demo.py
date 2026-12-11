r"""Creates a synthetic demo user with four weeks of talks, summaries, strengths and tasks, for the
progress email. Synthetic data only: the persona is Noa, the address is on the .test domain, and the
account is marked is_synthetic (the only place that flag is set).

    DATABASE_URL=postgresql+psycopg://... python scripts/seed_progress_demo.py [--reset]
    DATABASE_URL=postgresql+psycopg://... python scripts/seed_progress_demo.py --email ADDRESS

It writes the session schema's user, week and part rows and insight's summaries and tasks, in one
transaction. The account has an unusable password hash, so it cannot log in: the demo runs the
email through the internal endpoint instead (the script prints the command). Card titles are not
in the seed (they come from transcripts, which the seed does not write): the email shows the
texts without them.

Running it again replaces the demo user's rows. It refuses to touch any account that is not
marked synthetic.

With --email, the four weeks are attached to an existing test account instead, so its own app can
show the progress email card. The address must end in @example.com or be on a .test domain; any
other address is refused before anything is written. The account's own rows are left alone.

To run it on the EC2 server, from the repo root. The app folder in the container is read-only, so
the script is copied to /tmp there, and PYTHONPATH points at the app folder (it imports app.db):

    docker compose cp services/insight-service/scripts/seed_progress_demo.py \
        insight-service:/tmp/seed_progress_demo.py
    docker compose exec -T -e PYTHONPATH=/app/insight-service insight-service \
        python /tmp/seed_progress_demo.py --email ADDRESS
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402

from app.db import make_engine  # noqa: E402

SEED_USER_ID = uuid.UUID("00000000-0000-4000-8000-00000000d001")
SEED_EMAIL = "noa.progress.demo@example.test"  # synthetic, on the reserved .test domain
# The account cannot log in: this marker is not a hash that any login can match.
LOGIN_DISABLED_MARKER = "!synthetic-demo-account-cannot-log-in"
FIRST_WEEK_STARTS = date(2026, 11, 1)  # a Sunday; each week is seven days later
TALK_START = datetime(2026, 11, 1, 10, 0, tzinfo=UTC)
WEEKS = 4
TALKS_PER_WEEK = 2
TALK_LENGTH = timedelta(minutes=20)  # each synthetic talk lasts this long
TALK_SECONDS = int(TALK_LENGTH.total_seconds())  # session.part.seconds stores the length in seconds


@dataclass(frozen=True)
class DemoTalk:
    part_id: uuid.UUID
    week_id: uuid.UUID
    starts_at: datetime
    seconds: int  # the part's length, as session.part stores it
    feelings: tuple[str, ...]
    strengths: tuple[tuple[str, str], ...]  # (strength id, the internal note on how it showed)
    helped_cards: tuple[int, ...]
    user_tips: tuple[str, ...]


@dataclass(frozen=True)
class DemoTask:
    week_id: uuid.UUID
    text: str
    status: str


@dataclass(frozen=True)
class Options:
    reset: bool
    email: str | None


def parse_args(argv: list[str]) -> Options:
    parser = argparse.ArgumentParser(description="Seed the progress email demo (synthetic data).")
    parser.add_argument("--reset", action="store_true", help="replace the demo rows already there")
    parser.add_argument(
        "--email",
        help="attach the four weeks to this existing test account "
        "(an @example.com or .test address)",
    )
    args = parser.parse_args(argv)
    return Options(reset=args.reset, email=args.email)


def email_is_demo_address(address: str) -> bool:
    """True for an address on a demo domain: @example.com, or a .test domain. Case and spaces do not
    matter. Anything else is refused, so the demo never writes into an account on a real address."""
    local, separator, domain = address.strip().lower().partition("@")
    return bool(separator and local) and (domain == "example.com" or domain.endswith(".test"))


def demo_rows(
    owner: uuid.UUID = SEED_USER_ID,
) -> tuple[list[dict], list[DemoTalk], list[DemoTask]]:
    """The demo week rows, talks and tasks. Pure: the same every run for the same owner (ids are
    fixed by position). The owner only changes the week and part ids, so two accounts can hold the
    demo."""
    weeks: list[dict] = []
    talks: list[DemoTalk] = []
    tasks: list[DemoTask] = []
    for index in range(WEEKS):
        week_id = uuid.uuid5(owner, f"week-{index}")
        weeks.append(
            {
                "id": week_id,
                "starts_on": FIRST_WEEK_STARTS + timedelta(days=7 * index),
            }
        )
        for slot in range(TALKS_PER_WEEK):
            talks.append(_talk(index, slot, week_id, owner))
        tasks.append(DemoTask(week_id=week_id, text=TASKS[index][0], status=TASKS[index][1]))
    return weeks, talks, tasks


TASKS = (
    ("לחזור לשיחה עם חברה מהצבא", "done"),
    ("לשאול שכנה על חוג בשכונה", "done"),
    ("להירשם לחוג ציור", "open"),
    ("לצאת להליכה בשעה קבועה", "done"),
)

FEELINGS_BY_TALK = (
    ("loneliness", "longing"),
    ("sadness", "loneliness"),
    ("relief", "hope"),
    ("hope", "closeness"),
    ("loneliness",),
    ("relief",),
    ("hope", "joy"),
    ("calm", "hope"),
)

STRENGTHS_BY_TALK = (
    (("bravery", "פנתה לחברה אחרי הרבה זמן"),),
    (("honesty", "סיפרה על הקושי בגלוי"),),
    (("bravery", "הלכה לשיחה למרות הפחד"), ("hope", "דיברה על מה שיכול להשתנות")),
    (("hope", "חיפשה דרך להתקדם"),),
    (("kindness", "עזרה לשכנה עם הקניות"),),
    (("perseverance", "המשיכה בהליכות גם כשלא בא לה"),),
    (("hope", "תיארה תכנון לשבוע הבא"),),
    (("gratitude", "הודתה על שיחה טובה"),),
)


def _talk(week_index: int, slot: int, week_id: uuid.UUID, owner: uuid.UUID) -> DemoTalk:
    number = week_index * TALKS_PER_WEEK + slot
    starts = TALK_START + timedelta(days=7 * week_index, hours=slot * 9)
    if number % 2:  # every other talk in the evening: the growth point of the recurring feeling
        starts = starts.replace(hour=20)
    return DemoTalk(
        part_id=uuid.uuid5(owner, f"part-{number}"),
        week_id=week_id,
        starts_at=starts,
        seconds=TALK_SECONDS,
        feelings=FEELINGS_BY_TALK[number],
        strengths=STRENGTHS_BY_TALK[number],
        helped_cards=(7,) if number < 3 else (),
        user_tips=("הליכה בערב מרגיעה אותי",) if number == 3 else (),
    )


def seed(engine: Engine, *, reset: bool, email: str | None = None) -> None:
    if email is not None:
        attach(engine, email, reset=reset)
        return
    weeks, talks, tasks = demo_rows()
    with engine.begin() as connection:
        _check_and_clear(connection, reset=reset)
        _write_user(connection)
        _write_weeks_and_parts(connection, weeks, talks, SEED_USER_ID)
        _write_insight(connection, talks, tasks, SEED_USER_ID)


def attach(engine: Engine, email: str, *, reset: bool) -> None:
    """Puts the four demo weeks on an existing test account. Nothing is written for an address
    that is not a demo address, or that has no account."""
    if not email_is_demo_address(email):
        raise SystemExit("refused: --email must end in @example.com or be a .test address")
    address = email.strip().lower()
    with engine.begin() as connection:
        user_id = _account_id(connection, address)
        weeks, talks, tasks = demo_rows(owner=user_id)
        _check_attach(connection, weeks, reset=reset)
        if reset:
            _clear_demo(connection, weeks, talks)
        _check_no_clash(connection, user_id, weeks)
        _write_weeks_and_parts(connection, weeks, talks, user_id)
        _write_insight(connection, talks, tasks, user_id)


def _account_id(connection, address: str) -> uuid.UUID:
    user_id = connection.execute(
        text('SELECT id FROM session."user" WHERE email = :email'), {"email": address}
    ).scalar_one_or_none()
    if user_id is None:
        raise SystemExit("refused: no account has that address: sign up in the app first")
    return user_id


def _check_attach(connection, weeks: list[dict], *, reset: bool) -> None:
    if not reset and _count_ids(connection, "session.week", [week["id"] for week in weeks]):
        raise SystemExit("the demo weeks are already on this account: run again with --reset")


def _check_no_clash(connection, user_id: uuid.UUID, weeks: list[dict]) -> None:
    """A user has at most one week per start date, so the account must have no week on a demo
    date."""
    for week in weeks:
        clash = connection.execute(
            text(
                "SELECT count(*) FROM session.week "
                "WHERE user_id = :user AND starts_on = :starts AND id <> :id"
            ),
            {"user": user_id, "starts": week["starts_on"], "id": week["id"]},
        ).scalar_one()
        if clash:
            raise SystemExit(
                "refused: this account already has a week on one of the demo dates, "
                "so the demo cannot be added here (use another test account)"
            )


def _count_ids(connection, table: str, ids: list[uuid.UUID]) -> int:
    total = 0
    for row_id in ids:
        total += connection.execute(
            text(f"SELECT count(*) FROM {table} WHERE id = :id"), {"id": row_id}
        ).scalar_one()
    return total


def _clear_demo(connection, weeks: list[dict], talks: list[DemoTalk]) -> None:
    """Removes the demo rows by their own ids, so the account's other rows stay."""
    for talk in talks:
        connection.execute(
            text("DELETE FROM insight.part_summary WHERE part_id = :part"), {"part": talk.part_id}
        )
    for week in weeks:
        connection.execute(
            text("DELETE FROM insight.week_task WHERE week_id = :week"), {"week": week["id"]}
        )
    for talk in talks:
        connection.execute(text("DELETE FROM session.part WHERE id = :id"), {"id": talk.part_id})
    for week in weeks:
        connection.execute(text("DELETE FROM session.week WHERE id = :id"), {"id": week["id"]})


def _check_and_clear(connection, *, reset: bool) -> None:
    existing = connection.execute(
        text('SELECT is_synthetic FROM session."user" WHERE id = :id'), {"id": SEED_USER_ID}
    ).first()
    if existing is not None and not existing.is_synthetic:
        raise SystemExit("refused: that account is not marked synthetic")
    if existing is not None and not reset:
        raise SystemExit("the demo user exists: run again with --reset to replace its rows")
    params = {"id": SEED_USER_ID}
    connection.execute(
        text(
            "DELETE FROM session.part WHERE week_id IN "
            "(SELECT id FROM session.week WHERE user_id = :id)"
        ),
        params,
    )
    connection.execute(text("DELETE FROM session.week WHERE user_id = :id"), params)
    connection.execute(text('DELETE FROM session."user" WHERE id = :id'), params)
    for table in ("insight.part_summary", "insight.week_task", "insight.email_outbox"):
        connection.execute(text(f"DELETE FROM {table} WHERE user_id = :id"), params)


def _write_user(connection) -> None:
    connection.execute(
        text(
            'INSERT INTO session."user" (id, email, password_hash, birth_year, consent_at, '
            "terms_version, is_synthetic, created_at) VALUES (:id, :email, :hash, 1998, "
            ":now, 'synthetic', true, :now)"
        ),
        {
            "id": SEED_USER_ID,
            "email": SEED_EMAIL,
            "hash": LOGIN_DISABLED_MARKER,
            "now": TALK_START,
        },
    )


def _write_weeks_and_parts(
    connection, weeks: list[dict], talks: list[DemoTalk], user_id: uuid.UUID
) -> None:
    for week in weeks:
        # A week's seconds_used is the sum of its parts' seconds, as the app counts them.
        used = sum(talk.seconds for talk in talks if talk.week_id == week["id"])
        connection.execute(
            text(
                "INSERT INTO session.week (id, user_id, starts_on, seconds_used) "
                "VALUES (:id, :user, :starts, :used)"
            ),
            {"id": week["id"], "user": user_id, "starts": week["starts_on"], "used": used},
        )
    for talk in talks:
        connection.execute(
            text(
                "INSERT INTO session.part (id, week_id, langgraph_thread_id, started_at, "
                "last_activity_at, seconds, status) "
                "VALUES (:id, :week, :thread, :start, :last, :seconds, 'paused')"
            ),
            {
                "id": talk.part_id,
                "week": talk.week_id,
                "thread": f"demo-{talk.part_id}",
                "start": talk.starts_at,
                "last": talk.starts_at + TALK_LENGTH,
                "seconds": TALK_SECONDS,
            },
        )


def _write_insight(
    connection, talks: list[DemoTalk], tasks: list[DemoTask], user_id: uuid.UUID
) -> None:
    for talk in talks:
        connection.execute(
            text(
                "INSERT INTO insight.part_summary (id, part_id, week_id, user_id, topics, "
                "feelings, helped_cards, not_helped_cards, user_tips, skipped_llm, strengths, "
                "created_at) "
                "VALUES (:id, :part, :week, :user, 'נושא סינתטי', :feelings, :helped, '{}', "
                ":tips, false, CAST(:strengths AS jsonb), :created)"
            ),
            {
                "id": uuid.uuid5(SEED_USER_ID, f"summary-{talk.part_id}"),
                "part": talk.part_id,
                "week": talk.week_id,
                "user": user_id,
                "feelings": list(talk.feelings),
                "helped": list(talk.helped_cards),
                "tips": list(talk.user_tips),
                "strengths": json.dumps([{"id": s, "how": how} for s, how in talk.strengths]),
                "created": talk.starts_at + TALK_LENGTH,
            },
        )
    for task in tasks:
        connection.execute(
            text(
                "INSERT INTO insight.week_task (id, week_id, user_id, text, status, created_at) "
                "VALUES (:id, :week, :user, :text, :status, :created)"
            ),
            {
                "id": uuid.uuid5(SEED_USER_ID, f"task-{task.week_id}"),
                "week": task.week_id,
                "user": user_id,
                "text": task.text,
                "status": task.status,
                "created": TALK_START,
            },
        )


def main(argv: list[str]) -> int:
    options = parse_args(argv)
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    engine = make_engine(url)
    seed(engine, reset=options.reset, email=options.email)
    engine.dispose()
    if options.email is not None:
        print(f"Four demo weeks are on the test account {options.email.strip().lower()}.")
        print("Sign in as that account and open המסע שלי: the progress email card is there.")
        return 0
    print(f"Demo user {SEED_USER_ID} is ready ({WEEKS} weeks, {len(demo_rows()[1])} talks).")
    print(
        "Send its progress email through the internal endpoint with the internal token:\n"
        f"  POST /internal/users/{SEED_USER_ID}/progress-email"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
