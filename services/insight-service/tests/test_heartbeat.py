"""The heartbeat: each tick summarizes the paused parts with no summary yet, and closes the weeks
whose close notice was lost. Synthetic data only.

The clock is fixed, so "the last 14 days" is exact. Session-service and Bedrock are fakes.
"""

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import PartSummary, WeekSummary
from app.factory import create_insight_app
from app.heartbeat import Heartbeat
from app.model import SummaryDraft, SummaryModelError
from app.session_client import ClosedWeek, PausedPart, SessionUnavailable
from app.summaries import SummaryService
from app.tombstone import forget_user
from app.weeks import WeekService
from fakes import FakeSessionClient, FakeSummaryModel
from helpers import NOW, USER_ID, WEEK_ID, app_replies, transcript_of, user_says

WINDOW = timedelta(days=14)
EMPTY_PARTS = {"saved": 0, "skipped": 0, "already": 0, "deleted": 0, "failed": 0}
EMPTY_WEEKS = {"saved": 0, "already": 0, "deleted": 0, "failed": 0}


def heartbeat_for(
    summaries: SummaryService, weeks: WeekService, sessions: FakeSessionClient
) -> Heartbeat:
    return Heartbeat(
        summaries=summaries,
        weeks=weeks,
        sessions=sessions,
        clock=lambda: NOW,
        window=WINDOW,
    )


def paused(part_id: uuid.UUID) -> PausedPart:
    return PausedPart(user_id=USER_ID, part_id=part_id, week_id=WEEK_ID)


def a_part(sessions: FakeSessionClient, part_id: uuid.UUID) -> None:
    sessions.transcripts[part_id] = transcript_of(
        [
            user_says("Synthetic one."),
            app_replies("Synthetic.", cards=((3, "Card"),)),
            user_says("Synthetic two."),
        ]
    )
    sessions.paused.append(paused(part_id))


def rows(db: Session) -> list[PartSummary]:
    return list(db.scalars(select(PartSummary)))


def test_a_tick_summarizes_only_the_parts_without_a_summary(
    summaries: SummaryService,
    weeks: WeekService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    done, missing = uuid.uuid4(), uuid.uuid4()
    a_part(sessions, done)
    a_part(sessions, missing)
    model.answer(SummaryDraft(topics="", feelings=[], helped_cards=[], user_tips=[]))
    summaries.summarize(user_id=USER_ID, part_id=done, week_id=WEEK_ID)
    asked_before = len(sessions.transcript_calls)

    counts = heartbeat_for(summaries, weeks, sessions).tick()

    assert sessions.transcript_calls[asked_before:] == [missing]
    assert counts["parts"] == {**EMPTY_PARTS, "saved": 1, "already": 1}
    assert {row.part_id for row in rows(db)} == {done, missing}


def test_one_failing_part_does_not_stop_the_tick(
    summaries: SummaryService,
    weeks: WeekService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    broken, fine = uuid.uuid4(), uuid.uuid4()
    sessions.paused.append(paused(broken))  # no transcript: the session fake says unavailable
    a_part(sessions, fine)
    model.answer(SummaryDraft(topics="", feelings=[], helped_cards=[], user_tips=[]))

    counts = heartbeat_for(summaries, weeks, sessions).tick()

    assert counts["parts"] == {**EMPTY_PARTS, "saved": 1, "failed": 1}
    assert [row.part_id for row in rows(db)] == [fine]


def test_the_tick_asks_for_the_parts_of_the_last_fourteen_days(
    summaries: SummaryService, weeks: WeekService, sessions: FakeSessionClient
):
    heartbeat_for(summaries, weeks, sessions).tick()

    assert sessions.paused_since == [NOW - WINDOW]


def test_a_bedrock_failure_is_filled_by_the_next_tick(
    summaries: SummaryService,
    weeks: WeekService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    part_id = uuid.uuid4()
    a_part(sessions, part_id)
    heartbeat = heartbeat_for(summaries, weeks, sessions)
    model.fail(SummaryModelError("synthetic model failure"))

    first = heartbeat.tick()
    assert first["parts"]["failed"] == 1
    assert rows(db) == []

    model.answer(SummaryDraft(topics="", feelings=[], helped_cards=[], user_tips=[]))
    second = heartbeat.tick()

    assert second["parts"]["saved"] == 1
    assert [row.part_id for row in rows(db)] == [part_id]


def test_a_tick_skips_a_deleted_user_without_asking_session_for_the_transcript(
    engine,
    summaries: SummaryService,
    weeks: WeekService,
    sessions: FakeSessionClient,
):
    part_id = uuid.uuid4()
    a_part(sessions, part_id)
    forget_user(engine, USER_ID, NOW)

    counts = heartbeat_for(summaries, weeks, sessions).tick()

    assert counts["parts"] == {**EMPTY_PARTS, "deleted": 1}
    assert sessions.transcript_calls == []


def test_a_tick_closes_a_week_whose_close_notice_was_lost(
    db: Session,
    summaries: SummaryService,
    weeks: WeekService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
):
    part_id = uuid.uuid4()
    a_part(sessions, part_id)
    sessions.closed.append(ClosedWeek(user_id=USER_ID, week_id=WEEK_ID))
    model.answer(SummaryDraft(topics="", feelings=[], helped_cards=[], user_tips=[]))

    counts = heartbeat_for(summaries, weeks, sessions).tick()

    assert counts["weeks"] == {**EMPTY_WEEKS, "saved": 1}
    assert [row.week_id for row in db.scalars(select(WeekSummary))] == [WEEK_ID]


def test_a_session_outage_does_not_escape_the_beat(
    summaries: SummaryService, weeks: WeekService, sessions: FakeSessionClient
):
    sessions.paused_error = SessionUnavailable("synthetic outage")

    heartbeat_for(summaries, weeks, sessions).beat()  # logs and returns; the loop goes on


def test_the_heartbeat_thread_is_off_when_its_interval_is_zero(
    engine,
    summaries: SummaryService,
    weeks: WeekService,
    sessions: FakeSessionClient,
    progress,
):
    app = create_insight_app(
        engine,
        summaries=summaries,
        weeks=weeks,
        progress=progress,
        heartbeat=heartbeat_for(summaries, weeks, sessions),
        heartbeat_interval_s=0,
    )

    assert app.state.heartbeat_thread is None
