"""POST /internal/parts/paused: session-service's pause notice, as its insight client sends it.

The answer is 202 at once; the summary runs after it (TestClient runs background work before it
returns, so the tests can read the result). Synthetic data only (persona "Noa").
"""

import uuid

import pytest
from app.db import PartSummary
from app.model import SummaryDraft, SummaryModelError
from fakes import FakeSessionClient, FakeSummaryModel
from fastapi.testclient import TestClient
from helpers import USER_ID, WEEK_ID, app_replies, transcript_of, user_says
from sqlalchemy import select
from sqlalchemy.orm import Session

PAUSED = "/internal/parts/paused"


def notice(part_id: uuid.UUID) -> dict[str, str]:
    return {"user_id": str(USER_ID), "part_id": str(part_id), "week_id": str(WEEK_ID)}


def rows_for(db: Session, part_id: uuid.UUID) -> list[PartSummary]:
    return list(db.scalars(select(PartSummary).where(PartSummary.part_id == part_id)))


def a_part_with_two_messages(sessions: FakeSessionClient, part_id: uuid.UUID) -> None:
    sessions.transcripts[part_id] = transcript_of(
        [
            user_says("Synthetic one."),
            app_replies("Synthetic reply.", cards=((3, "Card"),)),
            user_says("Synthetic two."),
        ]
    )


def test_a_pause_is_accepted_with_202_and_summarized(
    client: TestClient,
    db: Session,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
):
    part_id = uuid.uuid4()
    a_part_with_two_messages(sessions, part_id)
    model.answer(SummaryDraft(topics="", feelings=[], helped_cards=[], user_tips=[]))

    response = client.post(PAUSED, json=notice(part_id))

    assert response.status_code == 202
    assert response.content == b""
    assert len(rows_for(db, part_id)) == 1


def test_a_pause_without_the_token_is_not_found(app, db: Session, sessions: FakeSessionClient):
    part_id = uuid.uuid4()
    sessions.transcripts[part_id] = transcript_of([user_says("Synthetic only message.")])

    response = TestClient(app).post(PAUSED, json=notice(part_id))

    assert response.status_code == 404
    assert rows_for(db, part_id) == []


def test_a_duplicate_pause_gives_one_summary(
    client: TestClient, db: Session, sessions: FakeSessionClient, model: FakeSummaryModel
):
    part_id = uuid.uuid4()
    a_part_with_two_messages(sessions, part_id)
    model.answer(SummaryDraft(topics="", feelings=[], helped_cards=[], user_tips=[]))

    first = client.post(PAUSED, json=notice(part_id))
    second = client.post(PAUSED, json=notice(part_id))

    assert first.status_code == second.status_code == 202
    assert len(rows_for(db, part_id)) == 1


def test_a_failed_summary_still_answers_202_and_saves_nothing(
    client: TestClient, db: Session, sessions: FakeSessionClient, model: FakeSummaryModel
):
    part_id = uuid.uuid4()
    a_part_with_two_messages(sessions, part_id)
    model.fail(SummaryModelError("synthetic model failure"))

    response = client.post(PAUSED, json=notice(part_id))

    assert response.status_code == 202
    assert rows_for(db, part_id) == []


@pytest.mark.parametrize("body", [{"user_id": "not-a-uuid", "part_id": "x", "week_id": "y"}])
def test_a_malformed_notice_is_a_validation_error(client: TestClient, body: dict):
    response = client.post(PAUSED, json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
