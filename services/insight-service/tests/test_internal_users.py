"""DELETE /internal/users/{id}: account delete reaches insight-service here. Synthetic data only."""

import uuid
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import PartSummary, WeekSummary, WeekTask
from helpers import TEST_INTERNAL_TOKEN

ROUTE = "/internal/users/{user_id}"
ERROR_FIELDS = {"code", "message", "request_id"}
NOW = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)


def add_rows_for(db: Session, user_id: uuid.UUID) -> None:
    """One row in each of the three tables, for one user. The persona is Noa in the examples."""
    week_id = uuid.uuid4()
    db.add(
        PartSummary(
            part_id=uuid.uuid4(),
            week_id=week_id,
            user_id=user_id,
            topics="Synthetic topic from Noa's talk",
            feelings=["sadness"],
            helped_cards=[1, 2],
            not_helped_cards=[3],
            user_tips=["Synthetic tip"],
            skipped_llm=False,
            created_at=NOW,
        )
    )
    db.add(
        WeekTask(
            week_id=week_id,
            user_id=user_id,
            text="Synthetic task: a short walk",
            status="open",
            created_at=NOW,
        )
    )
    db.add(
        WeekSummary(
            week_id=week_id,
            user_id=user_id,
            feelings=["hope"],
            helped_cards=[1],
            not_helped_cards=[],
            created_at=NOW,
        )
    )
    db.commit()


def count_rows(db: Session, model: type) -> int:
    return db.scalar(select(func.count()).select_from(model))


def test_delete_removes_the_users_rows_from_all_three_tables(client, db: Session):
    noa, other = uuid.uuid4(), uuid.uuid4()
    add_rows_for(db, noa)
    add_rows_for(db, other)

    response = client.delete(ROUTE.format(user_id=noa))

    assert response.status_code == 204
    assert response.content == b""
    assert [row.user_id for row in db.scalars(select(PartSummary))] == [other]
    assert [row.user_id for row in db.scalars(select(WeekTask))] == [other]
    assert [row.user_id for row in db.scalars(select(WeekSummary))] == [other]


def test_delete_leaves_no_rows_behind_for_the_user_in_any_table(client, db: Session):
    noa = uuid.uuid4()
    add_rows_for(db, noa)
    add_rows_for(db, noa)  # a second part and week for the same user

    response = client.delete(ROUTE.format(user_id=noa))

    assert response.status_code == 204
    assert count_rows(db, PartSummary) == 0
    assert count_rows(db, WeekTask) == 0
    assert count_rows(db, WeekSummary) == 0


def test_deleting_an_unknown_user_is_a_204_every_time(client):
    user_id = ROUTE.format(user_id=uuid.uuid4())

    first = client.delete(user_id)
    second = client.delete(user_id)

    assert first.status_code == 204
    assert second.status_code == 204


@pytest.mark.parametrize("headers", [{}, {"X-Internal-Token": "synthetic-wrong-token"}])
def test_a_missing_or_wrong_token_is_a_structured_404(app: FastAPI, headers: dict[str, str]):
    response = TestClient(app).delete(ROUTE.format(user_id=uuid.uuid4()), headers=headers)

    assert response.status_code == 404
    assert set(response.json()["error"]) == ERROR_FIELDS
    assert response.json()["error"]["code"] == "not_found"


def test_a_wrong_token_deletes_nothing(app: FastAPI, db: Session):
    noa = uuid.uuid4()
    add_rows_for(db, noa)

    TestClient(app).delete(
        ROUTE.format(user_id=noa), headers={"X-Internal-Token": "synthetic-wrong-token"}
    )

    assert count_rows(db, PartSummary) == 1


def test_no_token_is_refused_when_the_server_has_none_set(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.delenv("INTERNAL_TOKEN", raising=False)

    response = TestClient(app).delete(
        ROUTE.format(user_id=uuid.uuid4()), headers={"X-Internal-Token": TEST_INTERNAL_TOKEN}
    )

    assert response.status_code == 404


def test_the_internal_routes_are_hidden_from_swagger(app: FastAPI):
    paths = TestClient(app).get("/openapi.json").json()["paths"]

    assert not any(path.startswith("/internal") for path in paths)
