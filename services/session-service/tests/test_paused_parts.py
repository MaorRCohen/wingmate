"""GET /internal/parts/paused: the parts insight-service summarizes on its heartbeat.

A part is listed when it was paused or closed at or after `since`, for a user who is not being
deleted. Synthetic data only (persona "Noa").
"""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import Part
from helpers import TEST_INTERNAL_TOKEN, NOW, begin_deleting, part_row, signup, start_part

PAUSED = "/internal/parts/paused"
WINDOW = timedelta(days=14)


@pytest.fixture(autouse=True)
def server_token(internal: dict[str, str]) -> None:
    """Sets INTERNAL_TOKEN, the server's side of the token the calls below send."""


def listed(client: TestClient, since: Any, headers: dict[str, str] | None = None) -> Any:
    return client.get(
        PAUSED,
        params={"since": since.isoformat()},
        headers=headers if headers is not None else {"X-Internal-Token": TEST_INTERNAL_TOKEN},
    )


def test_a_paused_part_is_listed_with_its_user_week_and_part(client: TestClient):
    user = signup(client).json()
    part_id = start_part(client)
    assert client.post(f"/parts/{part_id}/pause").status_code == 200

    response = listed(client, NOW - WINDOW)

    assert response.status_code == 200
    assert response.json() == [
        {
            "user_id": user["id"],
            "part_id": part_id,
            "week_id": str(part_row(client, part_id).week_id),
        }
    ]


def test_an_active_part_is_not_listed(client: TestClient):
    signup(client)
    start_part(client)

    assert listed(client, NOW - WINDOW).json() == []


def test_a_part_paused_before_the_window_is_not_listed(client: TestClient, clock):
    signup(client)
    part_id = start_part(client)
    client.post(f"/parts/{part_id}/pause")
    clock.advance(WINDOW + timedelta(days=1))

    assert listed(client, clock() - WINDOW).json() == []


def test_a_closed_part_in_the_window_is_listed(client: TestClient):
    signup(client)
    part_id = start_part(client)
    client.post(f"/parts/{part_id}/pause")
    with Session(client.app.state.engine) as session:
        part = session.get(Part, part_row(client, part_id).id)
        part.status = "closed"
        session.commit()

    assert [item["part_id"] for item in listed(client, NOW - WINDOW).json()] == [part_id]


def test_a_part_of_a_user_being_deleted_is_not_listed(client: TestClient):
    user = signup(client).json()
    part_id = start_part(client)
    client.post(f"/parts/{part_id}/pause")
    begin_deleting(client, user["id"])

    assert listed(client, NOW - WINDOW).json() == []


def test_the_list_needs_the_internal_token(client: TestClient):
    signup(client)
    part_id = start_part(client)
    client.post(f"/parts/{part_id}/pause")

    response = listed(client, NOW - WINDOW, headers={})

    assert response.status_code == 404
