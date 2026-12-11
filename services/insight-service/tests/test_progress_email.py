"""The progress email end to end inside insight: periods, the send, retries, the address, deletes
and the internal endpoint. Mailer, session-service and Bedrock are fakes. Synthetic data (Noa)."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db import EmailOutbox
from app.heartbeat import Heartbeat
from app.mailer import MailError
from app.progress_email import MAX_ATTEMPTS, Outcome, ProgressEmails
from app.progress_report import TaskFacts, build_report
from app.progress_text import REASON_CALL_FAILED, ProgressTextError, plan_for
from app.session_client import SessionUnavailable
from app.tombstone import forget_user
from fakes import FakeProgressTracer
from helpers import NOW, USER_ID, app_replies, transcript_of, user_says
from progress_builders import NO_TITLES, WEEKS, add_talks, four_weeks, talk

ADDRESS = "noa.synthetic@example.test"
SECRET = "SECRET-NOTE"  # the note stored with each strength: it must never reach an email


def send_setup(sessions) -> None:
    sessions.emails[USER_ID] = ADDRESS


def seed_four_weeks(engine, tasks=()):
    add_talks(engine, USER_ID, four_weeks(), tasks)


def seed_weeks_five_to_eight(engine):
    more = [talk(index, feelings=["hope"], strengths=["kindness"]) for index in range(4, 8)]
    add_talks(engine, USER_ID, more)


def row_for(engine, period: str):
    with Session(engine) as session:
        return session.scalars(
            select(EmailOutbox).where(
                EmailOutbox.user_id == USER_ID, EmailOutbox.period_key == period
            )
        ).first()


def valid_answer(keys) -> dict[str, str]:
    """A model answer that passes the check: each text uses exactly its own slots, marked MODEL."""
    return {
        key: "MODEL " + " ".join("{" + slot + "}" for slot in slots) for key, slots in keys.items()
    }


def test_fewer_than_four_talk_weeks_sends_nothing(engine, progress, mailer, sessions):
    add_talks(engine, USER_ID, [talk(0), talk(1), talk(2)])
    send_setup(sessions)

    assert progress.request(USER_ID) is Outcome.NOT_READY
    assert mailer.sent == []


def test_four_talk_weeks_send_one_email_with_html_and_text(engine, progress, mailer, sessions):
    seed_four_weeks(engine)
    send_setup(sessions)

    assert progress.request(USER_ID) is Outcome.SENT

    (sent,) = mailer.sent
    assert sent.to == ADDRESS
    assert sent.subject == "Wingmate · דוח ההתקדמות שלך"
    assert "<table" in sent.body_html
    assert "בקצרה" in sent.body_text


def test_the_address_is_read_at_send_time_and_kept_nowhere(engine, progress, mailer, sessions):
    seed_four_weeks(engine)
    send_setup(sessions)

    progress.request(USER_ID)

    assert sessions.purposes == ["progress"]
    row = row_for(engine, "w4")
    assert ADDRESS not in row.body_text
    assert ADDRESS not in (row.body_html or "")
    with engine.connect() as connection:
        columns = connection.execute(
            text(
                "SELECT column_name FROM information_schema.columns WHERE table_schema = 'insight'"
            )
        ).scalars()
        assert not any("email" in name or "address" in name for name in columns)


def test_the_same_period_gets_no_second_email(engine, progress, mailer, sessions):
    seed_four_weeks(engine)
    send_setup(sessions)
    progress.request(USER_ID)

    assert progress.request(USER_ID) is Outcome.ALREADY
    assert len(mailer.sent) == 1


def test_the_next_period_is_keyed_by_the_talk_weeks_at_that_time(
    engine, progress, mailer, sessions
):
    seed_four_weeks(engine)
    send_setup(sessions)
    progress.request(USER_ID)
    seed_weeks_five_to_eight(engine)

    assert progress.request(USER_ID) is Outcome.SENT
    assert row_for(engine, "w8") is not None
    assert len(mailer.sent) == 2


def test_the_model_text_is_used_when_it_passes(engine, progress, mailer, sessions, text_model):
    seed_four_weeks(engine)
    send_setup(sessions)
    plan = plan_for(build_report(four_weeks(), [], NO_TITLES))
    text_model.answer = valid_answer(plan.keys)

    progress.request(USER_ID)

    assert "MODEL" in mailer.sent[0].body_text


def test_a_model_failure_still_sends_the_fallback(engine, progress, mailer, sessions, text_model):
    seed_four_weeks(engine)
    send_setup(sessions)
    text_model.error = ProgressTextError("synthetic failure")

    assert progress.request(USER_ID) is Outcome.SENT
    assert "MODEL" not in mailer.sent[0].body_text


def test_the_tracer_gets_the_pass_flag_and_the_reason_code_and_nothing_else(
    engine, sessions, mailer, text_model
):
    tracer = FakeProgressTracer()
    service = ProgressEmails(
        engine=engine,
        sessions=sessions,
        mailer=mailer,
        model=text_model,
        tracer=tracer,
        clock=lambda: NOW,
    )
    seed_four_weeks(engine)
    send_setup(sessions)
    text_model.error = ProgressTextError("synthetic failure")

    service.request(USER_ID)

    assert tracer.calls == [{"text_passed": False, "reason": REASON_CALL_FAILED}]


def test_a_how_note_never_reaches_the_email_or_its_row(engine, progress, mailer, sessions):
    seed_four_weeks(engine)
    send_setup(sessions)

    progress.request(USER_ID)

    row = row_for(engine, "w4")
    assert SECRET not in mailer.sent[0].body_text
    assert SECRET not in (mailer.sent[0].body_html or "")
    assert SECRET not in row.body_text
    assert SECRET not in (row.body_html or "")


def test_card_titles_come_from_the_transcripts_of_the_window(engine, progress, mailer, sessions):
    seed_four_weeks(engine)
    send_setup(sessions)
    for item in four_weeks():
        sessions.transcripts[item.part_id] = transcript_of(
            [
                user_says("Synthetic: thanks."),
                app_replies("Synthetic reply.", cards=((7, "כתיבה לפני השינה"),)),
            ]
        )

    progress.request(USER_ID)

    assert "כתיבה לפני השינה" in mailer.sent[0].body_text


def test_an_unreadable_transcript_leaves_the_card_out_and_still_sends(
    engine, progress, mailer, sessions
):
    seed_four_weeks(engine)
    send_setup(sessions)  # no transcripts: every read fails

    assert progress.request(USER_ID) is Outcome.SENT
    assert "כתיבה" not in mailer.sent[0].body_text


def test_a_user_with_no_address_gets_a_skipped_row_and_no_email(engine, progress, mailer, sessions):
    seed_four_weeks(engine)

    assert progress.request(USER_ID) is Outcome.SKIPPED
    assert mailer.sent == []
    assert row_for(engine, "w4").status == "skipped"


def test_a_failed_send_stays_pending_and_the_retry_sends_it(engine, progress, mailer, sessions):
    seed_four_weeks(engine)
    send_setup(sessions)
    mailer.error = MailError("SESException")

    assert progress.request(USER_ID) is Outcome.PENDING
    assert row_for(engine, "w4").status == "pending"

    mailer.error = None
    assert progress.retry_pending() == {"sent": 1}
    row = row_for(engine, "w4")
    assert row.status == "sent"
    assert row.attempts == 2
    assert row.sent_at is not None
    assert len(mailer.sent) == 1


def test_an_address_that_cannot_be_read_counts_as_an_attempt(engine, progress, mailer, sessions):
    seed_four_weeks(engine)
    sessions.email_error = SessionUnavailable("down")

    assert progress.request(USER_ID) is Outcome.PENDING
    assert row_for(engine, "w4").attempts == 1


def test_after_the_last_attempt_fails_the_row_is_failed(engine, progress, mailer, sessions):
    seed_four_weeks(engine)
    send_setup(sessions)
    mailer.error = MailError("SESException")
    progress.request(USER_ID)

    for _ in range(MAX_ATTEMPTS - 1):
        progress.retry_pending()

    row = row_for(engine, "w4")
    assert row.status == "failed"
    assert row.attempts == MAX_ATTEMPTS


def test_a_deleted_user_gets_nothing(engine, progress, mailer, sessions):
    seed_four_weeks(engine)
    send_setup(sessions)
    forget_user(engine, USER_ID, NOW)

    assert progress.request(USER_ID) is Outcome.DELETED
    assert mailer.sent == []


def test_the_internal_endpoint_answers_202_and_sends_after_the_answer(
    client, engine, sessions, mailer
):
    seed_four_weeks(engine)
    send_setup(sessions)

    response = client.post(f"/internal/users/{USER_ID}/progress-email")

    assert response.status_code == 202
    assert len(mailer.sent) == 1


def test_the_internal_endpoint_needs_the_token(app, engine, sessions, mailer):
    seed_four_weeks(engine)
    send_setup(sessions)
    anonymous = TestClient(app)

    response = anonymous.post(f"/internal/users/{USER_ID}/progress-email")

    assert response.status_code == 404
    assert mailer.sent == []


def test_the_heartbeat_tick_retries_pending_progress_emails(
    engine, sessions, mailer, progress, summaries, weeks
):
    seed_four_weeks(engine)
    send_setup(sessions)
    mailer.error = MailError("SESException")
    progress.request(USER_ID)
    mailer.error = None
    heartbeat = Heartbeat(
        summaries=summaries,
        weeks=weeks,
        sessions=sessions,
        clock=lambda: NOW,
        window=timedelta(days=14),
        progress=progress,
    )

    counts = heartbeat.tick()

    assert counts["progress"] == {"sent": 1}


def test_no_slot_is_left_unfilled_in_the_email(engine, progress, mailer, sessions):
    seed_four_weeks(engine, tasks=[TaskFacts(WEEKS[3], "לדבר עם חברה", "open")])
    send_setup(sessions)

    progress.request(USER_ID)

    assert "{" not in mailer.sent[0].body_text
    assert "{" not in mailer.sent[0].body_html
