"""HTTP endpoints for the budget: GET /budget, POST /parts, POST /parts/{id}/pause."""

import uuid
from datetime import datetime, timedelta
from unittest.mock import Mock

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.budget import Budget
from app.db import Part
from app.service import AccountService
from helpers import (
    NOA_EMAIL,
    NOA_SECOND_EMAIL,
    FakeClock,
    assert_error_format,
    israel,
    signup,
    use_up_the_budget,
)

BUDGET_FIELDS = {
    "minutes_left",
    "next_reset_at",
    "active_part_id",
    "week_closed",
    "in_crisis",
    "crisis_part_id",
}


def _noa(db: Session, clock: FakeClock):
    return AccountService(db, clock).find_by_email(NOA_EMAIL)


def test_budget_starts_at_fifty_minutes_with_the_next_thursday_reset(client: TestClient):
    signup(client)

    response = client.get("/budget")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == BUDGET_FIELDS
    assert body["minutes_left"] == 50
    assert datetime.fromisoformat(body["next_reset_at"]) == israel(2026, 12, 10)
    assert body["active_part_id"] is None
    assert body["week_closed"] is False


def test_budget_shows_minutes_used_and_the_active_part(
    client: TestClient, budget: Budget, clock: FakeClock, db: Session
):
    signup(client)
    part_id = client.post("/parts").json()["id"]
    part, _ = budget.start_or_get_part(_noa(db, clock))  # the active part the chat would use
    budget.record_message(part)
    clock.advance(timedelta(minutes=3))
    budget.record_message(part)

    body = client.get("/budget").json()

    assert body["minutes_left"] == 47
    assert body["active_part_id"] == part_id
    assert body["week_closed"] is False


def test_budget_after_the_week_closes(
    client: TestClient, budget: Budget, clock: FakeClock, db: Session
):
    signup(client)
    use_up_the_budget(budget, clock, _noa(db, clock))

    body = client.get("/budget").json()

    assert body["minutes_left"] == 0
    assert body["active_part_id"] is None
    assert body["week_closed"] is True


def test_post_parts_creates_a_part_then_returns_the_same_active_one(client: TestClient):
    signup(client)

    first = client.post("/parts")
    assert first.status_code == 201
    assert first.json()["status"] == "active"

    second = client.post("/parts")
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]


def test_a_new_part_can_start_after_a_pause(client: TestClient):
    signup(client)
    first_id = client.post("/parts").json()["id"]
    assert client.post(f"/parts/{first_id}/pause").status_code == 200

    response = client.post("/parts")

    assert response.status_code == 201
    assert response.json()["id"] != first_id


def _thread_id_of(db: Session, part_id: str) -> str:
    db.expire_all()  # read what the app just wrote, not a copy this session already holds
    return db.get(Part, uuid.UUID(part_id)).langgraph_thread_id


def test_a_part_started_after_a_pause_in_the_same_week_reuses_the_thread(
    client: TestClient, db: Session
):
    signup(client)
    first_id = client.post("/parts").json()["id"]
    client.post(f"/parts/{first_id}/pause")

    second_id = client.post("/parts").json()["id"]

    assert second_id != first_id
    assert _thread_id_of(db, second_id) == _thread_id_of(db, first_id)


def test_the_next_week_starts_a_new_thread(client: TestClient, clock: FakeClock, db: Session):
    signup(client)
    first_id = client.post("/parts").json()["id"]
    clock.set_to(israel(2026, 12, 10, 0, 0))  # Thursday midnight: the next week begins

    response = client.post("/parts")

    assert response.status_code == 201
    assert _thread_id_of(db, response.json()["id"]) != _thread_id_of(db, first_id)


def test_post_parts_when_the_budget_is_used_up_is_409_with_the_next_reset(
    client: TestClient, budget: Budget, clock: FakeClock, db: Session
):
    signup(client)
    use_up_the_budget(budget, clock, _noa(db, clock))

    response = client.post("/parts")

    assert response.status_code == 409
    body = response.json()
    assert_error_format(body)
    assert body["error"]["code"] == "conflict"
    assert "2026-12-10T00:00:00+02:00" in body["error"]["message"]


def test_pause_returns_200_and_tells_insight_once(client: TestClient, insight: Mock):
    signup(client)
    part_id = client.post("/parts").json()["id"]

    response = client.post(f"/parts/{part_id}/pause")

    assert response.status_code == 200
    assert response.json()["status"] == "paused"
    insight.part_paused.assert_called_once()


def test_pause_still_returns_200_when_insight_is_down(client: TestClient, insight: Mock):
    insight.part_paused.side_effect = httpx.ConnectError("insight-service is down")
    signup(client)
    part_id = client.post("/parts").json()["id"]

    response = client.post(f"/parts/{part_id}/pause")

    assert response.status_code == 200
    assert response.json()["status"] == "paused"


def test_pausing_a_closed_part_is_409(
    client: TestClient, budget: Budget, clock: FakeClock, db: Session
):
    signup(client)
    part = use_up_the_budget(budget, clock, _noa(db, clock))

    response = client.post(f"/parts/{part.id}/pause")

    assert response.status_code == 409
    assert_error_format(response.json())


def test_another_users_part_is_404(client: TestClient):
    signup(client)
    part_id = client.post("/parts").json()["id"]
    signup(client, email=NOA_SECOND_EMAIL)  # the cookie now belongs to the second account

    response = client.post(f"/parts/{part_id}/pause")

    assert response.status_code == 404
    assert_error_format(response.json())
    assert response.json()["error"]["code"] == "not_found"


def test_budget_and_part_routes_need_a_session(client: TestClient):
    unknown_part = uuid.uuid4()

    responses = [
        client.get("/budget"),
        client.post("/parts"),
        client.post(f"/parts/{unknown_part}/pause"),
    ]

    assert [response.status_code for response in responses] == [401, 401, 401]
