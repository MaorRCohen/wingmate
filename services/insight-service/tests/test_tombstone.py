"""The delete tombstone: after a delete, no row for the user appears, even when a summary or a week
close was in flight. Synthetic data only (persona "Noa").

The race is put where it can land: a fake session-service runs the delete in the middle of the
summary (right after the transcript is read), so the insert that follows must see the tombstone.
"""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db import DeletedUser, PartSummary, WeekSummary, WeekTask
from app.model import SummaryDraft
from app.session_client import PausedPart
from app.summaries import Outcome, SummaryService
from app.tombstone import Write, forget_user, write_unless_deleted
from app.weeks import WeekOutcome, WeekService
from fakes import FakeSessionClient, FakeSummaryModel
from helpers import NOW, USER_ID, WEEK_ID, app_replies, new_part_id, transcript_of, user_says

DELETE = "/internal/users/{user_id}"
ANSWER = SummaryDraft(
    topics="Synthetic topic.", feelings=["sadness"], helped_cards=[], user_tips=[]
)


def a_part(sessions: FakeSessionClient, part_id, agreed_task: str | None = None) -> None:
    transcript = transcript_of(
        [
            user_says("Synthetic one."),
            app_replies("Synthetic reply.", cards=((3, "Synthetic card three"),)),
            user_says("Synthetic two."),
        ]
    )
    transcript.agreed_task = agreed_task
    sessions.transcripts[part_id] = transcript
    sessions.paused.append(PausedPart(user_id=USER_ID, part_id=part_id, week_id=WEEK_ID))


def count(db: Session, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def test_a_delete_removes_the_rows_and_leaves_a_tombstone(client: TestClient, db: Session):
    db.add(
        PartSummary(
            part_id=uuid.uuid4(),
            week_id=WEEK_ID,
            user_id=USER_ID,
            topics="Synthetic",
            feelings=[],
            helped_cards=[],
            not_helped_cards=[],
            user_tips=[],
            skipped_llm=True,
            created_at=NOW,
        )
    )
    db.commit()

    response = client.delete(DELETE.format(user_id=USER_ID))

    assert response.status_code == 204
    assert count(db, PartSummary) == 0
    assert [row.user_id for row in db.scalars(select(DeletedUser))] == [USER_ID]


def test_a_delete_of_an_unknown_user_still_leaves_a_tombstone_and_a_second_delete_changes_nothing(
    client: TestClient, db: Session
):
    stranger = uuid.uuid4()

    first = client.delete(DELETE.format(user_id=stranger))
    second = client.delete(DELETE.format(user_id=stranger))

    assert first.status_code == second.status_code == 204
    assert [row.user_id for row in db.scalars(select(DeletedUser))] == [stranger]


def test_a_summary_in_flight_during_a_delete_leaves_no_row(
    engine: Engine,
    summaries: SummaryService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    part_id = new_part_id()
    a_part(sessions, part_id)
    model.answer(ANSWER)
    sessions.on_transcript = lambda: forget_user(engine, USER_ID, NOW)  # the delete lands here

    outcome = summaries.summarize(user_id=USER_ID, part_id=part_id, week_id=WEEK_ID)

    assert outcome is Outcome.DELETED
    assert count(db, PartSummary) == 0
    assert sessions.memory_writes == []  # nor memory


def test_a_week_close_in_flight_during_a_delete_leaves_no_week_rows(
    engine: Engine,
    summaries: SummaryService,
    weeks: WeekService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    part_id = new_part_id()
    a_part(sessions, part_id, agreed_task="Synthetic task: a short walk")
    model.answer(ANSWER)
    summaries.summarize(user_id=USER_ID, part_id=part_id, week_id=WEEK_ID)  # the part is ready
    # The close reads the agreed task from the transcript next; the delete lands at that read.
    sessions.on_transcript = lambda: forget_user(engine, USER_ID, NOW)

    outcome = weeks.close(user_id=USER_ID, week_id=WEEK_ID)

    assert outcome is WeekOutcome.DELETED
    assert count(db, WeekSummary) == 0
    assert count(db, WeekTask) == 0
    assert count(db, PartSummary) == 0


def test_each_table_refuses_a_write_for_a_deleted_user(engine: Engine, db: Session):
    forget_user(engine, USER_ID, NOW)
    part_row = dict(
        id=uuid.uuid4(),
        part_id=uuid.uuid4(),
        week_id=WEEK_ID,
        user_id=USER_ID,
        topics="Synthetic",
        feelings=[],
        helped_cards=[],
        not_helped_cards=[],
        user_tips=[],
        skipped_llm=True,
        created_at=NOW,
    )
    week_row = dict(
        id=uuid.uuid4(),
        week_id=WEEK_ID,
        user_id=USER_ID,
        feelings=[],
        helped_cards=[],
        not_helped_cards=[],
        created_at=NOW,
    )
    task_row = dict(
        id=uuid.uuid4(),
        week_id=WEEK_ID,
        user_id=USER_ID,
        text="Synthetic task",
        status="open",
        user_report=None,
        created_at=NOW,
    )

    results = [
        write_unless_deleted(
            engine,
            USER_ID,
            insert(table).values(**row).on_conflict_do_nothing().returning(table.id),
        )
        for table, row in ((PartSummary, part_row), (WeekSummary, week_row), (WeekTask, task_row))
    ]

    assert results == [Write.DELETED, Write.DELETED, Write.DELETED]
    assert count(db, PartSummary) == count(db, WeekSummary) == count(db, WeekTask) == 0


def test_the_tombstone_records_when_the_account_was_deleted(engine: Engine, db: Session):
    forget_user(engine, USER_ID, NOW)

    assert db.scalar(select(DeletedUser.deleted_at)) == NOW
