"""Creates a synthetic demo user with four weeks of talks, summaries, strengths and tasks, for the
progress email. Synthetic data only: the persona is Noa, the address is on the .test domain, and the
account is marked is_synthetic (the only place that flag is set).

    DATABASE_URL=postgresql+psycopg://... python scripts/seed_progress_demo.py [--reset]

It writes the session schema's user, week and part rows and insight's summaries and tasks, in one
transaction. The account has an unusable password hash, so it cannot log in: the demo runs the
email through the internal endpoint instead (the script prints the command). Card titles are not
in the seed (they come from transcripts, which the seed does not write): the email shows the
texts without them.

Running it again replaces the demo user's rows. It refuses to touch any account that is not
marked synthetic.
"""

from __future__ import annotations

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


@dataclass(frozen=True)
class DemoTalk:
    part_id: uuid.UUID
    week_id: uuid.UUID
    starts_at: datetime
    feelings: tuple[str, ...]
    strengths: tuple[tuple[str, str], ...]  # (strength id, the internal note on how it showed)
    helped_cards: tuple[int, ...]
    user_tips: tuple[str, ...]


@dataclass(frozen=True)
class DemoTask:
    week_id: uuid.UUID
    text: str
    status: str


def demo_rows() -> tuple[list[dict], list[DemoTalk], list[DemoTask]]:
    """The demo week rows, talks and tasks. Pure: the same every run (ids are fixed by position)."""
    weeks: list[dict] = []
    talks: list[DemoTalk] = []
    tasks: list[DemoTask] = []
    for index in range(WEEKS):
        week_id = uuid.uuid5(SEED_USER_ID, f"week-{index}")
        weeks.append(
            {
                "id": week_id,
                "starts_on": FIRST_WEEK_STARTS + timedelta(days=7 * index),
            }
        )
        for slot in range(TALKS_PER_WEEK):
            talks.append(_talk(index, slot, week_id))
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


def _talk(week_index: int, slot: int, week_id: uuid.UUID) -> DemoTalk:
    number = week_index * TALKS_PER_WEEK + slot
    starts = TALK_START + timedelta(days=7 * week_index, hours=slot * 9)
    if number % 2:  # every other talk in the evening: the growth point of the recurring feeling
        starts = starts.replace(hour=20)
    return DemoTalk(
        part_id=uuid.uuid5(SEED_USER_ID, f"part-{number}"),
        week_id=week_id,
        starts_at=starts,
        feelings=FEELINGS_BY_TALK[number],
        strengths=STRENGTHS_BY_TALK[number],
        helped_cards=(7,) if number < 3 else (),
        user_tips=("הליכה בערב מרגיעה אותי",) if number == 3 else (),
    )


def seed(engine: Engine, *, reset: bool) -> None:
    weeks, talks, tasks = demo_rows()
    with engine.begin() as connection:
        _check_and_clear(connection, reset=reset)
        _write_session(connection, weeks, talks)
        _write_insight(connection, talks, tasks)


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


def _write_session(connection, weeks: list[dict], talks: list[DemoTalk]) -> None:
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
    for week in weeks:
        connection.execute(
            text(
                "INSERT INTO session.week (id, user_id, starts_on, seconds_used) "
                "VALUES (:id, :user, :starts, 0)"
            ),
            {"id": week["id"], "user": SEED_USER_ID, "starts": week["starts_on"]},
        )
    for talk in talks:
        connection.execute(
            text(
                "INSERT INTO session.part (id, week_id, langgraph_thread_id, started_at, "
                "last_activity_at, status) VALUES (:id, :week, :thread, :start, :last, 'paused')"
            ),
            {
                "id": talk.part_id,
                "week": talk.week_id,
                "thread": f"demo-{talk.part_id}",
                "start": talk.starts_at,
                "last": talk.starts_at + timedelta(minutes=30),
            },
        )


def _write_insight(connection, talks: list[DemoTalk], tasks: list[DemoTask]) -> None:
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
                "user": SEED_USER_ID,
                "feelings": list(talk.feelings),
                "helped": list(talk.helped_cards),
                "tips": list(talk.user_tips),
                "strengths": json.dumps([{"id": s, "how": how} for s, how in talk.strengths]),
                "created": talk.starts_at + timedelta(minutes=30),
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
                "user": SEED_USER_ID,
                "text": task.text,
                "status": task.status,
                "created": TALK_START,
            },
        )


def main(argv: list[str]) -> int:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    engine = make_engine(url)
    seed(engine, reset="--reset" in argv)
    engine.dispose()
    print(f"Demo user {SEED_USER_ID} is ready ({WEEKS} weeks, {len(demo_rows()[1])} talks).")
    print(
        "Send its progress email through the internal endpoint with the internal token:\n"
        f"  POST /internal/users/{SEED_USER_ID}/progress-email"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
