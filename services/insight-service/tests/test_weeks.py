"""Closing a week: its summary (the union of the parts), its task, idempotence, and the catch-up.

Session-service and Bedrock are fakes. Synthetic data only (persona "Noa").
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import PartSummary, WeekSummary, WeekTask
from app.model import SummaryDraft, SummaryModelError
from app.session_client import PausedPart
from app.summaries import SummaryService
from app.weeks import WeekFailed, WeekOutcome, WeekService
from fakes import FakeSessionClient, FakeSummaryModel
from helpers import USER_ID, WEEK_ID, app_replies, new_part_id, transcript_of, user_says

CARD_THREE = (3, "Synthetic card three")
CARD_FOUR = (4, "Synthetic card four")
ANSWER = SummaryDraft(
    topics="Synthetic topic.",
    feelings=["sadness", "hope"],
    helped_cards=[4],
    user_tips=[],
)


def add_part(sessions: FakeSessionClient, part_id: uuid.UUID, cards, agreed_task=None) -> None:
    """A part of the week: a reply citing `cards`, and a no_help message after it."""
    transcript = transcript_of(
        [
            user_says("Synthetic first message."),
            app_replies("Synthetic reply.", cards=cards),
            user_says("Synthetic: that did not help.", reaction="no_help"),
        ]
    )
    transcript.agreed_task = agreed_task
    sessions.transcripts[part_id] = transcript
    sessions.paused.append(PausedPart(user_id=USER_ID, part_id=part_id, week_id=WEEK_ID))


def rows(db: Session, model) -> list:
    return list(db.scalars(select(model)))


def test_closing_a_week_builds_its_summary_as_the_union_of_its_parts(
    weeks: WeekService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    add_part(sessions, new_part_id(), cards=(CARD_THREE,))
    add_part(sessions, new_part_id(), cards=(CARD_FOUR,))
    model.answer(ANSWER)

    outcome = weeks.close(user_id=USER_ID, week_id=WEEK_ID)

    assert outcome is WeekOutcome.SAVED
    (week,) = rows(db, WeekSummary)
    assert week.feelings == ["sadness", "hope"]
    assert week.helped_cards == [4]  # card 4 was cited in the second part only
    # Each part's no_help message names its reply's card. Both parts share a fake time, so the
    # order between them is not fixed: the set is what matters here.
    assert sorted(week.not_helped_cards) == [3, 4]


def test_the_task_is_the_agreed_task_of_the_latest_transcript_that_has_one(
    weeks: WeekService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    add_part(sessions, new_part_id(), cards=(CARD_THREE,), agreed_task="Synthetic task A")
    add_part(sessions, new_part_id(), cards=(CARD_FOUR,), agreed_task="Synthetic task B")
    model.answer(ANSWER)

    weeks.close(user_id=USER_ID, week_id=WEEK_ID)

    (task,) = rows(db, WeekTask)
    assert task.text == "Synthetic task B"
    assert task.status == "open"
    assert task.user_report is None


def test_a_week_with_no_agreed_task_gets_no_task_row(
    weeks: WeekService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    add_part(sessions, new_part_id(), cards=(CARD_THREE,))
    model.answer(ANSWER)

    weeks.close(user_id=USER_ID, week_id=WEEK_ID)

    assert len(rows(db, WeekSummary)) == 1
    assert rows(db, WeekTask) == []


def test_a_second_close_of_the_week_saves_nothing_and_asks_nothing(
    weeks: WeekService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    add_part(sessions, new_part_id(), cards=(CARD_THREE,), agreed_task="Synthetic task")
    model.answer(ANSWER)
    weeks.close(user_id=USER_ID, week_id=WEEK_ID)
    calls_after_first = len(model.prompts)

    second = weeks.close(user_id=USER_ID, week_id=WEEK_ID)

    assert second is WeekOutcome.ALREADY
    assert len(rows(db, WeekSummary)) == 1
    assert len(rows(db, WeekTask)) == 1
    assert len(model.prompts) == calls_after_first


def test_closing_summarizes_a_part_that_has_no_summary_yet(
    summaries: SummaryService,
    weeks: WeekService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    done, missing = new_part_id(), new_part_id()
    add_part(sessions, done, cards=(CARD_THREE,))
    add_part(sessions, missing, cards=(CARD_FOUR,))
    model.answer(ANSWER)
    summaries.summarize(user_id=USER_ID, part_id=done, week_id=WEEK_ID)

    weeks.close(user_id=USER_ID, week_id=WEEK_ID)

    assert {row.part_id for row in rows(db, PartSummary)} == {done, missing}
    assert len(rows(db, WeekSummary)) == 1


def test_a_part_that_cannot_be_summarized_leaves_the_week_for_later(
    weeks: WeekService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    add_part(sessions, new_part_id(), cards=(CARD_THREE,), agreed_task="Synthetic task")
    model.fail(SummaryModelError("synthetic model failure"))

    with pytest.raises(WeekFailed):
        weeks.close(user_id=USER_ID, week_id=WEEK_ID)
    assert rows(db, WeekSummary) == []
    assert rows(db, WeekTask) == []

    model.answer(ANSWER)
    assert weeks.close(user_id=USER_ID, week_id=WEEK_ID) is WeekOutcome.SAVED
    assert len(rows(db, WeekSummary)) == 1


def test_the_close_notice_is_answered_202_and_the_week_is_built_after_it(
    client: TestClient,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    add_part(sessions, new_part_id(), cards=(CARD_THREE,), agreed_task="Synthetic task")
    model.answer(ANSWER)

    response = client.post(
        "/internal/weeks/closed", json={"user_id": str(USER_ID), "week_id": str(WEEK_ID)}
    )

    assert response.status_code == 202
    assert response.content == b""
    assert len(rows(db, WeekSummary)) == 1
    assert db.scalar(select(func.count()).select_from(WeekTask)) == 1
