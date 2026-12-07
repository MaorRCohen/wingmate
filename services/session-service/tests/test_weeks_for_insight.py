"""What insight-service asks of session for the week close: the parts of one week, and the weeks
closed in a window. Synthetic data only (persona "Noa").
"""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import Week
from helpers import TEST_INTERNAL_TOKEN, NOW, part_row, signup, start_part

PAUSED = "/internal/parts/paused"
CLOSED = "/internal/weeks/closed"
WINDOW = timedelta(days=14)


@pytest.fixture(autouse=True)
def server_token(internal: dict[str, str]) -> None:
    """Sets INTERNAL_TOKEN, the server's side of the token the calls below send."""


def get(client: TestClient, path: str, **params: Any) -> Any:
    return client.get(path, params=params, headers={"X-Internal-Token": TEST_INTERNAL_TOKEN})


def test_the_parts_of_one_week_are_listed_without_a_time_window(client: TestClient):
    signup(client)
    first = start_part(client)
    client.post(f"/parts/{first}/pause")
    second = start_part(client)
    client.post(f"/parts/{second}/pause")
    week = str(part_row(client, first).week_id)

    response = get(client, PAUSED, week_id=week)

    assert response.status_code == 200
    # Both parts ended at the same fake-clock time, so their order is not what this checks.
    assert sorted(item["part_id"] for item in response.json()) == sorted([first, second])


def test_a_request_for_parts_needs_a_time_window_or_a_week(client: TestClient):
    response = get(client, PAUSED)

    assert response.status_code == 422


def test_a_closed_week_in_the_window_is_listed_for_the_close(client: TestClient):
    user = signup(client).json()
    part_id = start_part(client)
    week_id = part_row(client, part_id).week_id
    with Session(client.app.state.engine) as session:
        session.get(Week, week_id).closed_at = NOW
        session.commit()

    response = get(client, CLOSED, since=(NOW - WINDOW).isoformat())

    assert response.status_code == 200
    assert response.json() == [{"user_id": user["id"], "week_id": str(week_id)}]


def test_a_week_closed_before_the_window_is_not_listed(client: TestClient):
    signup(client)
    part_id = start_part(client)
    week_id = part_row(client, part_id).week_id
    with Session(client.app.state.engine) as session:
        session.get(Week, week_id).closed_at = NOW - WINDOW - timedelta(days=1)
        session.commit()

    response = get(client, CLOSED, since=(NOW - WINDOW).isoformat())

    assert response.json() == []


def test_the_closed_weeks_need_the_token(client: TestClient):
    response = client.get(CLOSED, params={"since": NOW.isoformat()}, headers={})

    assert response.status_code == 404
