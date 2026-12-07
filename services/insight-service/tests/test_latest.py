"""GET /internal/users/{id}/latest (what the next talk starts from), and
PATCH /internal/weeks/{id}/task (how the task went). Synthetic data only (persona "Noa").
"""

import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import PartSummary, WeekTask
from helpers import NOW, USER_ID, WEEK_ID

LATEST = "/internal/users/{user_id}/latest"
TASK = "/internal/weeks/{week_id}/task"


def part_summary(created_at, topics: str, feelings: list[str]) -> PartSummary:
    return PartSummary(
        part_id=uuid.uuid4(),
        week_id=WEEK_ID,
        user_id=USER_ID,
        topics=topics,
        feelings=feelings,
        helped_cards=[],
        not_helped_cards=[],
        user_tips=[],
        skipped_llm=False,
        created_at=created_at,
    )


def task(week_id, status: str, created_at, text: str = "Synthetic task") -> WeekTask:
    return WeekTask(
        week_id=week_id,
        user_id=USER_ID,
        text=text,
        status=status,
        user_report=None,
        created_at=created_at,
    )


def test_latest_gives_the_last_part_and_the_open_task(client: TestClient, db: Session):
    db.add_all(
        [
            part_summary(NOW - timedelta(days=2), "Synthetic older topic.", ["anger"]),
            part_summary(NOW - timedelta(days=1), "Synthetic newer topic.", ["sadness", "hope"]),
            task(WEEK_ID, "open", NOW, text="Synthetic: a short walk"),
        ]
    )
    db.commit()

    body = client.get(LATEST.format(user_id=USER_ID)).json()

    assert body == {
        "part": {"topics": "Synthetic newer topic.", "feelings": ["sadness", "hope"]},
        "task": {"week_id": str(WEEK_ID), "text": "Synthetic: a short walk"},
    }


def test_latest_is_null_when_nothing_is_known(client: TestClient):
    body = client.get(LATEST.format(user_id=uuid.uuid4())).json()

    assert body == {"part": None, "task": None}


def test_a_task_that_is_no_longer_open_is_not_the_open_task(client: TestClient, db: Session):
    db.add(task(WEEK_ID, "done", NOW))
    db.commit()

    body = client.get(LATEST.format(user_id=USER_ID)).json()

    assert body["task"] is None


def test_the_task_report_sets_the_status_and_the_users_words(client: TestClient, db: Session):
    db.add(task(WEEK_ID, "open", NOW))
    db.commit()

    response = client.patch(
        TASK.format(week_id=WEEK_ID),
        json={"status": "done", "user_report": "Synthetic: I did it on Friday."},
    )

    assert response.status_code == 204
    db.expire_all()
    row = db.query(WeekTask).one()
    assert row.status == "done"
    assert row.user_report == "Synthetic: I did it on Friday."


def test_a_task_report_for_a_week_with_no_task_is_not_found(client: TestClient):
    response = client.patch(TASK.format(week_id=uuid.uuid4()), json={"status": "skipped"})

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_a_task_report_takes_only_done_or_skipped(client: TestClient, db: Session):
    db.add(task(WEEK_ID, "open", NOW))
    db.commit()

    response = client.patch(TASK.format(week_id=WEEK_ID), json={"status": "open"})

    assert response.status_code == 422
