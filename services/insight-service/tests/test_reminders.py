"""Email reminders: the rules, the outbox, and the send. Synthetic data only (persona "Noa").

The clock is frozen and moved by hand. session-service and the mailer are fakes: no network. The
send window is 18:00-20:00 in Asia/Jerusalem, which is 16:00-18:00 UTC in December.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import EmailOutbox
from app.heartbeat import Heartbeat
from app.mailer import MailError, MemoryMailer
from app.reminder_text import SUBJECT, TEXTS, body_for
from app.reminders import Reminders, backoff_after
from app.session_client import ReminderCandidate, SessionUnavailable
from app.summaries import SummaryService
from app.tombstone import forget_user
from app.weeks import WeekService
from fakes import FakeSessionClient, FakeTracer
from helpers import NOW, USER_ID

ADDRESS = "noa@example.com"  # synthetic
WEEK = timedelta(days=7)
HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
IN_WINDOW = datetime(2026, 12, 7, 16, 0, tzinfo=UTC)  # 18:00 in Israel
BEFORE_WINDOW = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)  # 17:00 in Israel
AFTER_WINDOW = datetime(2026, 12, 7, 18, 0, tzinfo=UTC)  # 20:00 in Israel


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock(IN_WINDOW)


@pytest.fixture
def mailer() -> MemoryMailer:
    return MemoryMailer()


@pytest.fixture
def reminders(
    engine: Engine,
    sessions: FakeSessionClient,
    mailer: MemoryMailer,
    clock: Clock,
    tracer: FakeTracer,
) -> Reminders:
    return Reminders(engine=engine, sessions=sessions, mailer=mailer, clock=clock, tracer=tracer)


def candidate(clock: Clock, **overrides: object) -> ReminderCandidate:
    """Noa: registered 10 days ago, last talked 2 days ago, 30 minutes left, reset in 5 days."""
    now = clock.now
    fields: dict[str, object] = {
        "user_id": USER_ID,
        "registered_at": now - 10 * DAY,
        "last_conversation_at": now - 2 * DAY,
        "minutes_left": 30,
        "next_reset_at": now + 5 * DAY,
    }
    fields.update(overrides)
    return ReminderCandidate(**fields)


def consenting(sessions: FakeSessionClient, clock: Clock, **overrides: object) -> None:
    sessions.candidates = [candidate(clock, **overrides)]
    sessions.emails[USER_ID] = ADDRESS


def outbox(engine: Engine) -> list[EmailOutbox]:
    with Session(engine) as session:
        return list(session.scalars(select(EmailOutbox).order_by(EmailOutbox.created_at)))


def seed_sent(engine: Engine, sent_at: datetime, user_id: uuid.UUID = USER_ID) -> None:
    """A reminder that was sent earlier, written straight into the outbox."""
    with Session(engine) as session:
        session.add(
            EmailOutbox(
                id=uuid.uuid4(),
                user_id=user_id,
                kind="reminder",
                period_key=sent_at.isoformat(),  # unique per seeded reminder
                status="sent",
                attempts=1,
                body_text=TEXTS[0],
                created_at=sent_at,
                sent_at=sent_at,
            )
        )
        session.commit()


def seed_sent_all(engine: Engine, *moments: datetime) -> None:
    for moment in moments:
        seed_sent(engine, moment)


# --- the three triggers ---------------------------------------------------------------------------


def test_a_user_quiet_for_24_hours_is_sent_a_reminder(
    reminders: Reminders, sessions: FakeSessionClient, clock: Clock, mailer: MemoryMailer
):
    consenting(sessions, clock, last_conversation_at=clock.now - 24 * HOUR)

    counts = reminders.run()

    assert counts == {"queued": 1, "sent": 1, "skipped": 0, "failed": 0}
    assert [mail.to for mail in mailer.sent] == [ADDRESS]


def test_a_user_quiet_for_23_hours_is_not_reminded(
    reminders: Reminders, sessions: FakeSessionClient, clock: Clock, mailer: MemoryMailer
):
    consenting(sessions, clock, last_conversation_at=clock.now - 23 * HOUR)

    assert reminders.run() == {"queued": 0, "sent": 0, "skipped": 0, "failed": 0}
    assert mailer.sent == []


def test_a_user_who_never_talked_is_reminded_24_hours_after_registration(
    reminders: Reminders, sessions: FakeSessionClient, clock: Clock, mailer: MemoryMailer
):
    consenting(sessions, clock, last_conversation_at=None, registered_at=clock.now - 24 * HOUR)

    reminders.run()

    assert len(mailer.sent) == 1


def test_a_user_who_never_talked_and_joined_23_hours_ago_is_not_reminded(
    reminders: Reminders, sessions: FakeSessionClient, clock: Clock, mailer: MemoryMailer
):
    consenting(sessions, clock, last_conversation_at=None, registered_at=clock.now - 23 * HOUR)

    reminders.run()

    assert mailer.sent == []


def test_a_reminder_is_due_24_hours_before_the_week_resets(
    reminders: Reminders, sessions: FakeSessionClient, clock: Clock, mailer: MemoryMailer
):
    consenting(
        sessions, clock, last_conversation_at=clock.now - HOUR, next_reset_at=clock.now + 24 * HOUR
    )

    reminders.run()

    assert len(mailer.sent) == 1


def test_a_reset_25_hours_away_is_not_yet_a_reason(
    reminders: Reminders, sessions: FakeSessionClient, clock: Clock, mailer: MemoryMailer
):
    consenting(
        sessions, clock, last_conversation_at=clock.now - HOUR, next_reset_at=clock.now + 25 * HOUR
    )

    reminders.run()

    assert mailer.sent == []


def test_a_user_who_talked_recently_and_has_a_week_ahead_gets_nothing(
    reminders: Reminders, sessions: FakeSessionClient, clock: Clock, mailer: MemoryMailer
):
    consenting(
        sessions, clock, last_conversation_at=clock.now - HOUR, next_reset_at=clock.now + 3 * DAY
    )

    reminders.run()

    assert mailer.sent == []


# --- ten minutes left ----------------------------------------------------------------------------


def test_nine_minutes_left_is_too_few_and_ten_is_enough(
    reminders: Reminders, sessions: FakeSessionClient, clock: Clock, mailer: MemoryMailer
):
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY, minutes_left=9)
    reminders.run()
    assert mailer.sent == []

    sessions.candidates = [
        candidate(clock, last_conversation_at=clock.now - 3 * DAY, minutes_left=10)
    ]
    reminders.run()
    assert len(mailer.sent) == 1


# --- at most two a week, at least 48 hours apart -----------------------------------------------


def test_at_most_two_reminders_in_one_week_window(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    # Both earlier reminders were answered (the last conversation came after them), so no backoff.
    seed_sent_all(engine, clock.now - 6 * DAY, clock.now - 5 * DAY)
    consenting(
        sessions,
        clock,
        last_conversation_at=clock.now - 3 * DAY,
        next_reset_at=clock.now + 12 * HOUR,
    )

    reminders.run()

    assert mailer.sent == []


def test_one_earlier_reminder_in_the_week_leaves_room_for_one_more(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    seed_sent(engine, clock.now - 5 * DAY)
    consenting(
        sessions,
        clock,
        last_conversation_at=clock.now - 3 * DAY,
        next_reset_at=clock.now + 12 * HOUR,
    )

    reminders.run()

    assert len(mailer.sent) == 1


def test_reminders_from_the_week_before_do_not_count_toward_the_cap(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    seed_sent_all(engine, clock.now - 9 * DAY, clock.now - 8 * DAY)  # before this week's start
    consenting(
        sessions,
        clock,
        last_conversation_at=clock.now - 3 * DAY,
        next_reset_at=clock.now + 12 * HOUR,
    )

    reminders.run()

    assert len(mailer.sent) == 1


def test_a_second_reminder_waits_48_hours_after_an_unanswered_one(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    seed_sent(engine, clock.now - 47 * HOUR)  # after her last talk, so unanswered
    consenting(sessions, clock, last_conversation_at=clock.now - 50 * HOUR)

    reminders.run()
    assert mailer.sent == []

    clock.now += HOUR  # 48 hours after it, and still inside the window (19:00 in Israel)
    reminders.run()
    assert len(mailer.sent) == 1


# --- backoff after unanswered reminders --------------------------------------------------------


def test_after_two_unanswered_reminders_the_next_one_waits_14_days(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    seed_sent_all(engine, clock.now - 20 * DAY, clock.now - 10 * DAY)
    consenting(sessions, clock, last_conversation_at=clock.now - 25 * DAY)

    reminders.run()

    assert mailer.sent == []  # 10 days since the last one: not yet 14


def test_after_two_unanswered_reminders_the_next_one_comes_after_14_days(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    seed_sent_all(engine, clock.now - 20 * DAY, clock.now - 15 * DAY)
    consenting(sessions, clock, last_conversation_at=clock.now - 25 * DAY)

    reminders.run()

    assert len(mailer.sent) == 1


def test_after_three_unanswered_reminders_the_next_one_waits_30_days(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    seed_sent_all(engine, clock.now - 60 * DAY, clock.now - 50 * DAY, clock.now - 20 * DAY)
    consenting(sessions, clock, last_conversation_at=clock.now - 70 * DAY)

    reminders.run()

    assert mailer.sent == []  # 20 days since the last one is not 30


def test_after_three_unanswered_reminders_the_next_one_comes_after_30_days(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    seed_sent_all(engine, clock.now - 60 * DAY, clock.now - 50 * DAY, clock.now - 40 * DAY)
    consenting(sessions, clock, last_conversation_at=clock.now - 70 * DAY)

    reminders.run()

    assert len(mailer.sent) == 1


def test_the_backoff_steps_are_48_hours_then_14_days_then_30_days():
    assert backoff_after(0) == backoff_after(1) == timedelta(hours=48)
    assert backoff_after(2) == timedelta(days=14)
    assert backoff_after(3) == timedelta(days=30)
    assert backoff_after(9) == timedelta(days=30)


def test_a_conversation_after_the_reminders_resets_the_pace(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    seed_sent_all(engine, clock.now - 20 * DAY, clock.now - 15 * DAY)  # all answered: she came back
    consenting(sessions, clock, last_conversation_at=clock.now - 2 * DAY)

    reminders.run()

    assert len(mailer.sent) == 1  # normal again: a 48-hour gap is all that is needed


# --- the send window ----------------------------------------------------------------------------


def test_a_reminder_decided_before_18_waits_and_goes_out_in_the_window(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    clock.now = BEFORE_WINDOW
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY)

    assert reminders.run()["sent"] == 0
    assert [row.status for row in outbox(engine)] == ["pending"]
    assert mailer.sent == []

    clock.now = IN_WINDOW
    assert reminders.run()["sent"] == 1
    assert [row.status for row in outbox(engine)] == ["sent"]


def test_a_pending_reminder_waits_after_20_too(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    clock.now = BEFORE_WINDOW
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY)
    reminders.run()

    clock.now = AFTER_WINDOW  # 20:00: the window is over
    reminders.run()

    assert [row.status for row in outbox(engine)] == ["pending"]
    assert mailer.sent == []


# --- one per day, pending at most one ----------------------------------------------------------


def test_a_second_pass_queues_nothing_more_while_one_is_pending(
    reminders: Reminders, sessions: FakeSessionClient, clock: Clock, engine: Engine
):
    clock.now = BEFORE_WINDOW
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY)

    first = reminders.run()
    clock.now += timedelta(minutes=30)  # still before the window
    second = reminders.run()

    assert first["queued"] == 1
    assert second["queued"] == 0
    assert len(outbox(engine)) == 1


def test_the_outbox_key_is_one_reminder_per_user_per_day(engine: Engine):
    row = {
        "user_id": USER_ID,
        "kind": "reminder",
        "period_key": "2026-12-07",
        "status": "pending",
        "attempts": 0,
        "body_text": TEXTS[0],
        "created_at": NOW,
    }
    with Session(engine) as session:
        session.add(EmailOutbox(id=uuid.uuid4(), **row))
        session.commit()
    with Session(engine) as session:
        session.add(EmailOutbox(id=uuid.uuid4(), **row))
        with pytest.raises(IntegrityError, match="uq_email_outbox_user_kind_period"):
            session.commit()


# --- retries ------------------------------------------------------------------------------------


def test_a_failed_send_is_retried_on_each_pass_then_marked_failed(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
    tracer: FakeTracer,
):
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY)
    mailer.error = MailError("MessageRejected")

    reminders.run()
    assert [(row.status, row.attempts) for row in outbox(engine)] == [("pending", 1)]

    clock.now += timedelta(minutes=5)
    reminders.run()
    assert [(row.status, row.attempts) for row in outbox(engine)] == [("pending", 2)]

    clock.now += timedelta(minutes=5)
    counts = reminders.run()
    assert [(row.status, row.attempts) for row in outbox(engine)] == [("failed", 3)]
    assert counts["failed"] == 1
    assert tracer.calls[-1] == {"sent": 0, "skipped": 0, "failed": 1}

    clock.now += timedelta(minutes=5)
    reminders.run()  # a failed row is not tried again
    assert [(row.status, row.attempts) for row in outbox(engine)] == [("failed", 3)]
    assert mailer.sent == []


def test_a_retry_that_works_sends_once_and_counts_the_attempts(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY)
    mailer.error = MailError("Throttling")
    reminders.run()

    mailer.error = None
    clock.now += timedelta(minutes=5)
    reminders.run()

    assert [(row.status, row.attempts) for row in outbox(engine)] == [("sent", 2)]
    assert len(mailer.sent) == 1


def test_an_address_that_cannot_be_read_counts_as_a_failed_attempt(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY)
    sessions.email_error = SessionUnavailable("session-service answered 503")

    reminders.run()

    assert [(row.status, row.attempts) for row in outbox(engine)] == [("pending", 1)]
    assert mailer.sent == []


# --- consent, the address, and the send-time checks -------------------------------------------


def test_a_user_without_consent_gets_nothing_and_no_address_is_asked_for(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    sessions.candidates = []  # session-service lists only the users who turned reminders on

    reminders.run()

    assert outbox(engine) == []
    assert sessions.email_requests == []
    assert mailer.sent == []


def test_the_address_is_read_at_send_time_and_stored_nowhere(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    clock.now = BEFORE_WINDOW
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY)
    reminders.run()
    assert sessions.email_requests == []  # queuing does not need the address

    clock.now = IN_WINDOW
    reminders.run()

    assert sessions.email_requests == [USER_ID]
    assert sessions.purposes == ["reminder"]
    assert mailer.sent[0].to == ADDRESS
    assert mailer.sent[0].subject == SUBJECT
    with engine.connect() as connection:
        stored = connection.execute(text("SELECT * FROM insight.email_outbox")).all()
    assert stored
    assert ADDRESS not in repr(stored)


def test_a_user_whose_consent_is_gone_by_send_time_is_skipped(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    clock.now = BEFORE_WINDOW
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY)
    reminders.run()

    clock.now = IN_WINDOW
    sessions.candidates = []  # no longer a candidate
    reminders.run()

    assert [row.status for row in outbox(engine)] == ["skipped"]
    assert mailer.sent == []


def test_an_address_missing_at_send_time_means_the_row_is_skipped(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY)
    sessions.emails.clear()  # session-service answers 404

    reminders.run()

    assert [row.status for row in outbox(engine)] == ["skipped"]
    assert mailer.sent == []


def test_a_user_who_talked_before_the_send_is_not_reminded(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    clock.now = BEFORE_WINDOW
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY)
    reminders.run()

    clock.now = IN_WINDOW
    consenting(sessions, clock, last_conversation_at=clock.now - timedelta(minutes=5))
    reminders.run()

    assert [row.status for row in outbox(engine)] == ["skipped"]
    assert mailer.sent == []


def test_minutes_used_up_before_the_send_stop_the_reminder(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    clock.now = BEFORE_WINDOW
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY)
    reminders.run()

    clock.now = IN_WINDOW
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY, minutes_left=4)
    reminders.run()

    assert [row.status for row in outbox(engine)] == ["skipped"]
    assert mailer.sent == []


# --- the texts ----------------------------------------------------------------------------------


def test_the_first_reminder_uses_the_first_text_and_the_texts_take_turns():
    assert body_for(0) == TEXTS[0]
    assert body_for(1) == TEXTS[1]
    assert body_for(len(TEXTS)) == TEXTS[0]
    assert len(set(TEXTS)) == 5


def test_no_text_talks_about_minutes_money_or_a_deadline():
    banned = ("דקות", "תשלום", "פרימיום", "premium", "נגמר", "שייגמר", "לפני שהזמן", "הזדמנות")
    for body in TEXTS:
        assert not any(word in body.lower() for word in banned), body


def test_a_queued_reminder_carries_the_next_text_for_that_user(
    reminders: Reminders,
    sessions: FakeSessionClient,
    clock: Clock,
    engine: Engine,
    mailer: MemoryMailer,
):
    clock.now = BEFORE_WINDOW
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY)
    reminders.run()

    assert [row.body_text for row in outbox(engine)] == [TEXTS[0]]
    assert mailer.sent == []  # the body is what the send uses; nothing went out before the window


# --- the pass as a whole, counts and the pulse ------------------------------------------------


def test_a_pass_records_its_counts_only_when_it_did_something(
    reminders: Reminders, sessions: FakeSessionClient, clock: Clock, tracer: FakeTracer
):
    reminders.run()
    assert tracer.calls == []

    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY)
    reminders.run()

    assert tracer.calls == [{"sent": 1, "skipped": 0, "failed": 0}]


def test_the_heartbeat_runs_the_reminders_after_the_parts_and_weeks(
    engine: Engine,
    summaries: SummaryService,
    weeks: WeekService,
    sessions: FakeSessionClient,
    reminders: Reminders,
    clock: Clock,
    mailer: MemoryMailer,
):
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY)
    heartbeat = Heartbeat(
        summaries=summaries,
        weeks=weeks,
        sessions=sessions,
        clock=clock,
        window=timedelta(days=14),
        reminders=reminders,
    )

    counts = heartbeat.tick()

    assert counts["reminders"]["sent"] == 1
    assert len(mailer.sent) == 1


def test_a_reminder_failure_does_not_stop_the_tick(
    summaries: SummaryService,
    weeks: WeekService,
    sessions: FakeSessionClient,
    reminders: Reminders,
    clock: Clock,
):
    sessions.candidates_error = SessionUnavailable("session-service answered 503")
    heartbeat = Heartbeat(
        summaries=summaries,
        weeks=weeks,
        sessions=sessions,
        clock=clock,
        window=timedelta(days=14),
        reminders=reminders,
    )

    counts = heartbeat.tick()

    assert counts["parts"] == {"saved": 0, "skipped": 0, "already": 0, "deleted": 0, "failed": 0}
    assert counts["reminders"] == {"error": 1}


# --- the delete --------------------------------------------------------------------------------


def test_a_delete_removes_the_outbox_rows(
    engine: Engine, sessions: FakeSessionClient, clock: Clock, reminders: Reminders
):
    seed_sent_all(engine, clock.now - 20 * DAY, clock.now - 15 * DAY)
    assert len(outbox(engine)) == 2

    forget_user(engine, USER_ID, clock.now)

    assert outbox(engine) == []


def test_a_deleted_user_gets_no_new_row_and_no_email(
    engine: Engine,
    sessions: FakeSessionClient,
    clock: Clock,
    reminders: Reminders,
    mailer: MemoryMailer,
):
    forget_user(engine, USER_ID, clock.now)
    consenting(sessions, clock, last_conversation_at=clock.now - 3 * DAY)

    reminders.run()

    assert outbox(engine) == []
    assert mailer.sent == []
