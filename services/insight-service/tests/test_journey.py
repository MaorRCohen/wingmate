"""The journey (GET /internal/users/{id}/journey) and one week's delete. Synthetic data only.

The persona is Noa in the examples. The rows are added straight to the tables; the routes read and
delete them the way session-service calls them.
"""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from wingmate_common.feelings import FEELINGS

from app.db import PartSummary, WeekSummary, WeekTask
from helpers import TEST_INTERNAL_TOKEN

JOURNEY = "/internal/users/{user_id}/journey"
WEEK = "/internal/users/{user_id}/weeks/{week_id}"
USER_DELETE = "/internal/users/{user_id}"
ERROR_FIELDS = {"code", "message", "request_id"}
NOW = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)


def add_part(
    db: Session,
    user_id: uuid.UUID,
    week_id: uuid.UUID,
    *,
    topics: str,
    feelings: list[str],
    minutes: int = 0,
) -> None:
    db.add(
        PartSummary(
            part_id=uuid.uuid4(),
            week_id=week_id,
            user_id=user_id,
            topics=topics,
            feelings=feelings,
            helped_cards=[],
            not_helped_cards=[],
            user_tips=[],
            skipped_llm=False,
            created_at=NOW + timedelta(minutes=minutes),
        )
    )
    db.commit()


def add_week_summary(
    db: Session, user_id: uuid.UUID, week_id: uuid.UUID, feelings: list[str]
) -> None:
    db.add(
        WeekSummary(
            week_id=week_id,
            user_id=user_id,
            feelings=feelings,
            helped_cards=[],
            not_helped_cards=[],
            created_at=NOW,
        )
    )
    db.commit()


def add_task(
    db: Session, user_id: uuid.UUID, week_id: uuid.UUID, *, text: str, status: str = "open"
) -> None:
    db.add(
        WeekTask(
            week_id=week_id,
            user_id=user_id,
            text=text,
            status=status,
            created_at=NOW,
        )
    )
    db.commit()


def count(db: Session, model: type, user_id: uuid.UUID) -> int:
    return db.scalar(select(func.count()).select_from(model).where(model.user_id == user_id))


def journey_of(client: TestClient, user_id: uuid.UUID) -> list[dict]:
    response = client.get(JOURNEY.format(user_id=user_id))
    assert response.status_code == 200
    return response.json()["weeks"]


def test_a_week_with_a_summary_takes_its_feelings_and_the_topics_oldest_first(
    client: TestClient, db: Session
):
    noa, week = uuid.uuid4(), uuid.uuid4()
    # Added out of order on purpose: the topics come back oldest first.
    add_part(db, noa, week, topics="Second talk: a new job", feelings=["fear_worry"], minutes=30)
    add_part(db, noa, week, topics="First talk: the move", feelings=["sadness"])
    add_week_summary(db, noa, week, feelings=["hope", "sadness"])

    assert journey_of(client, noa) == [
        {
            "week_id": str(week),
            "feelings": ["hope", "sadness"],
            "topics": ["First talk: the move", "Second talk: a new job"],
            "task": None,
        }
    ]


def test_without_a_week_summary_the_feelings_are_the_parts_each_once_in_order(
    client: TestClient, db: Session
):
    noa, week = uuid.uuid4(), uuid.uuid4()
    add_part(db, noa, week, topics="Synthetic talk one", feelings=["sadness", "hope"])
    add_part(db, noa, week, topics="Synthetic talk two", feelings=["hope", "calm"], minutes=10)

    [entry] = journey_of(client, noa)

    assert entry["feelings"] == ["sadness", "hope", "calm"]


def test_a_week_with_only_a_task_has_no_feelings_and_no_topics(client: TestClient, db: Session):
    noa, week = uuid.uuid4(), uuid.uuid4()
    add_task(db, noa, week, text="Synthetic task: a short walk", status="done")

    assert journey_of(client, noa) == [
        {
            "week_id": str(week),
            "feelings": [],
            "topics": [],
            "task": {"text": "Synthetic task: a short walk", "status": "done"},
        }
    ]


def test_a_blank_part_topic_is_not_listed(client: TestClient, db: Session):
    noa, week = uuid.uuid4(), uuid.uuid4()
    add_part(db, noa, week, topics="   ", feelings=["calm"])

    [entry] = journey_of(client, noa)

    assert entry["topics"] == []
    assert entry["feelings"] == ["calm"]


def test_the_open_task_and_the_skipped_one_are_both_shown_with_their_status(
    client: TestClient, db: Session
):
    noa, first, second = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    add_task(db, noa, first, text="Synthetic task one", status="skipped")
    add_task(db, noa, second, text="Synthetic task two", status="open")

    tasks = {entry["week_id"]: entry["task"] for entry in journey_of(client, noa)}

    assert tasks == {
        str(first): {"text": "Synthetic task one", "status": "skipped"},
        str(second): {"text": "Synthetic task two", "status": "open"},
    }


def test_a_user_sees_only_their_own_weeks(client: TestClient, db: Session):
    noa, other, week = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    add_part(db, other, week, topics="Another user's talk", feelings=["joy"])

    assert journey_of(client, noa) == []


def test_the_journey_is_empty_for_a_user_who_is_being_deleted(client: TestClient, db: Session):
    noa, week = uuid.uuid4(), uuid.uuid4()
    add_part(db, noa, week, topics="Synthetic talk", feelings=["calm"])
    add_week_summary(db, noa, week, feelings=["calm"])

    assert client.delete(USER_DELETE.format(user_id=noa)).status_code == 204

    assert journey_of(client, noa) == []


def test_every_feeling_in_the_journey_is_one_of_the_closed_list(client: TestClient, db: Session):
    noa, week = uuid.uuid4(), uuid.uuid4()
    known = {item.id for item in FEELINGS}
    add_week_summary(db, noa, week, feelings=["hope"])

    [entry] = journey_of(client, noa)

    assert set(entry["feelings"]) <= known


def test_deleting_a_week_removes_its_three_kinds_of_row_and_nothing_else(
    client: TestClient, db: Session
):
    noa, week, other_week = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    add_part(db, noa, week, topics="Synthetic talk", feelings=["sadness"])
    add_week_summary(db, noa, week, feelings=["sadness"])
    add_task(db, noa, week, text="Synthetic task")
    add_part(db, noa, other_week, topics="Synthetic talk two", feelings=["hope"])
    add_task(db, noa, other_week, text="Synthetic task two")

    response = client.delete(WEEK.format(user_id=noa, week_id=week))

    assert response.status_code == 204
    assert response.content == b""
    assert [entry["week_id"] for entry in journey_of(client, noa)] == [str(other_week)]
    assert count(db, PartSummary, noa) == 1
    assert count(db, WeekSummary, noa) == 0
    assert count(db, WeekTask, noa) == 1


def test_a_week_delete_never_touches_another_users_rows_for_the_same_week_id(
    client: TestClient, db: Session
):
    noa, other, week = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    add_part(db, noa, week, topics="Noa's talk", feelings=["calm"])
    add_task(db, other, week, text="Another user's task")

    assert client.delete(WEEK.format(user_id=noa, week_id=week)).status_code == 204

    assert count(db, PartSummary, noa) == 0
    assert count(db, WeekTask, other) == 1


def test_deleting_an_unknown_week_or_user_is_a_204_every_time(client: TestClient):
    noa = uuid.uuid4()

    first = client.delete(WEEK.format(user_id=noa, week_id=uuid.uuid4()))
    second = client.delete(WEEK.format(user_id=noa, week_id=uuid.uuid4()))

    assert first.status_code == 204
    assert second.status_code == 204


def test_a_week_delete_is_repeatable(client: TestClient, db: Session):
    noa, week = uuid.uuid4(), uuid.uuid4()
    add_task(db, noa, week, text="Synthetic task")

    first = client.delete(WEEK.format(user_id=noa, week_id=week))
    second = client.delete(WEEK.format(user_id=noa, week_id=week))

    assert first.status_code == 204
    assert second.status_code == 204
    assert count(db, WeekTask, noa) == 0


def test_the_journey_and_the_week_delete_need_the_internal_token(app: FastAPI, db: Session):
    noa, week = uuid.uuid4(), uuid.uuid4()
    add_task(db, noa, week, text="Synthetic task")
    wrong = {"X-Internal-Token": "synthetic-wrong-token"}
    anonymous = TestClient(app)

    for response in (
        anonymous.get(JOURNEY.format(user_id=noa)),
        anonymous.delete(WEEK.format(user_id=noa, week_id=week)),
        TestClient(app).get(JOURNEY.format(user_id=noa), headers=wrong),
        TestClient(app).delete(WEEK.format(user_id=noa, week_id=week), headers=wrong),
    ):
        assert response.status_code == 404
        assert set(response.json()["error"]) == ERROR_FIELDS
        assert response.json()["error"]["code"] == "not_found"
    assert count(db, WeekTask, noa) == 1  # the refused delete removed nothing


def test_a_valid_token_reads_the_journey(app: FastAPI, db: Session):
    noa, week = uuid.uuid4(), uuid.uuid4()
    add_task(db, noa, week, text="Synthetic task")

    response = TestClient(app).get(
        JOURNEY.format(user_id=noa), headers={"X-Internal-Token": TEST_INTERNAL_TOKEN}
    )

    assert response.status_code == 200
    assert response.json()["weeks"][0]["task"]["text"] == "Synthetic task"
