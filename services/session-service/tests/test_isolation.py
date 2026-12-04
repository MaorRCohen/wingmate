"""Cross-user isolation: user B reaches none of user A's data through any endpoint.

Noa (user A) has data in every table. The second synthetic user (user B) signs in and calls each
endpoint that takes an id with Noa's ids. Every call answers 404 and Noa's data does not change.
Synthetic persona "Noa" only.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import Citation, Part, RiskAlert, Week
from helpers import (
    NOA_SECOND_EMAIL,
    assert_error_format,
    sign_in,
    signup,
    thread_messages,
)

Request = Callable[[dict[str, Any]], tuple[str, str, Any]]
ID_ENDPOINTS: list[Any] = [
    pytest.param(lambda ids: ("POST", f"/parts/{ids['part_id']}/pause", None), id="pause"),
    pytest.param(
        lambda ids: ("POST", "/chat", {"part_id": ids["part_id"], "message": "Synthetic."}),
        id="chat",
    ),
    pytest.param(
        lambda ids: ("POST", "/safety/check-in", {"part_id": ids["part_id"], "score": 8}),
        id="check-in",
    ),
    pytest.param(lambda ids: ("GET", f"/history/weeks/{ids['week_id']}", None), id="read-week"),
    pytest.param(
        lambda ids: ("DELETE", f"/history/weeks/{ids['week_id']}", None), id="delete-week"
    ),
    pytest.param(
        lambda ids: ("PATCH", f"/memories/{ids['memory_key']}", {"text": "Changed."}),
        id="edit-memory",
    ),
    pytest.param(
        lambda ids: ("DELETE", f"/memories/{ids['memory_key']}", None), id="delete-memory"
    ),
]


def snapshot(client: TestClient, ids: dict[str, Any]) -> dict[str, Any]:
    """Everything of Noa's that the endpoints above could change, read without any cookie."""
    user_id = uuid.UUID(ids["user_id"])
    week_id = uuid.UUID(ids["week_id"])
    with Session(client.app.state.engine) as session:
        week = session.get(Week, week_id)
        parts = session.scalars(select(Part).where(Part.week_id == week_id).order_by(Part.id)).all()
        return {
            "week": (week.seconds_used, week.closed_at),
            "parts": [(p.id, p.status, p.seconds, p.crisis_since, p.careful_mode) for p in parts],
            "citations": session.scalar(
                select(func.count()).select_from(Citation).join(Part).where(Part.week_id == week_id)
            ),
            "risk_alerts": session.scalar(
                select(func.count()).select_from(RiskAlert).where(RiskAlert.user_id == user_id)
            ),
            "messages": [m.content for m in thread_messages(client, ids["part_id"])],
            "memories": [
                (m.key, m.text, m.updated_at)
                for m in client.app.state.memories.list_for(user_id)
            ],
        }


@pytest.mark.parametrize("request_for", ID_ENDPOINTS)
def test_another_users_id_is_not_found_and_changes_nothing(
    client: TestClient, noa_data: dict[str, Any], request_for: Request
):
    before = snapshot(client, noa_data)
    signup(client, email=NOA_SECOND_EMAIL)  # now user B is signed in

    method, path, body = request_for(noa_data)
    response = client.request(method, path, json=body)

    assert response.status_code == 404, response.text
    assert_error_format(response.json())
    sign_in(client)  # back to Noa, to read her data
    assert snapshot(client, noa_data) == before


def test_another_users_lists_show_none_of_noas_data(client: TestClient, noa_data: dict[str, Any]):
    signup(client, email=NOA_SECOND_EMAIL)

    assert client.get("/memories").json() == []
    assert client.get("/history/weeks").json() == []
    assert client.get("/budget").json()["active_part_id"] is None
