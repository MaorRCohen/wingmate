"""Shared test helpers. Synthetic persona "Noa" only: no real personal data anywhere."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from langchain_core.messages import BaseMessage
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.responses import Response

from app.budget import Budget
from app.db import Part, RiskAlert, User, Week

TEST_JWT_SECRET = "synthetic-jwt-secret-for-tests-only"  # test value only, never a real secret
# test value only, never a real secret
TEST_INTERNAL_TOKEN = "synthetic-internal-token-for-tests-only"
SESSION_COOKIE = "wingmate_session"
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)  # the fake "today": a Thursday, 14:00 in Israel
ISRAEL = ZoneInfo("Asia/Jerusalem")
NOA_EMAIL = "noa@example.com"
NOA_SECOND_EMAIL = "noa.second@example.com"  # a second synthetic account, for "not yours" checks
NOA_PASSWORD = "noa-synthetic-password"
NOA_BIRTH_DATE = date(1995, 6, 14)
ERROR_FIELDS = {"code", "message", "request_id"}


class FakeClock:
    """Injected in place of the real clock: time only moves when a test moves it."""

    def __init__(self, now: datetime) -> None:
        self._now = now

    def __call__(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now += delta

    def set_to(self, now: datetime) -> None:
        self._now = now


def israel(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    """A wall-clock time in Israel, the zone the weekly reset is counted in."""
    return datetime(year, month, day, hour, minute, tzinfo=ISRAEL)


def use_up_the_budget(budget: Budget, clock: FakeClock, user: User) -> Part:
    """Starts a part and sends messages 3 minutes apart until the week's 50 minutes are used up."""
    part, _ = budget.start_or_get_part(user)
    budget.record_message(part)  # the first message adds nothing
    for _ in range(17):
        clock.advance(timedelta(minutes=3))
        if budget.record_message(part):
            break
    return part


def signup_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "email": NOA_EMAIL,
        "password": NOA_PASSWORD,
        "birth_date": NOA_BIRTH_DATE.isoformat(),
        "confirm_18": True,
        "consent": True,
    }
    body.update(overrides)
    return body


def signup(client: TestClient, **overrides: Any) -> Any:
    return client.post("/auth/signup", json=signup_body(**overrides))


def set_cookie_attributes(response: Response, name: str = SESSION_COOKIE) -> set[str]:
    """The Set-Cookie header for one cookie, as lowercase attributes ("httponly", "path=/", ...)."""
    headers = [h for h in response.headers.get_list("set-cookie") if h.startswith(f"{name}=")]
    assert len(headers) == 1, f"expected one Set-Cookie for {name}, got {headers}"
    parts = [part.strip().lower() for part in headers[0].split(";")]
    return set(parts[1:])


def assert_error_format(body: dict) -> None:
    assert set(body) == {"error"}
    assert set(body["error"]) == ERROR_FIELDS
    assert all(
        isinstance(body["error"][field], str) and body["error"][field] for field in ERROR_FIELDS
    )


def start_part(client: TestClient) -> str:
    response = client.post("/parts")
    assert response.status_code in (200, 201), response.text
    return response.json()["id"]


def send(client: TestClient, part_id: str, text: str) -> Any:
    return client.post("/chat", json={"part_id": str(part_id), "message": text})


def check_in(client: TestClient, part_id: str, score: int) -> Any:
    return client.post("/safety/check-in", json={"part_id": str(part_id), "score": score})


def part_row(client: TestClient, part_id: str) -> Part:
    with Session(client.app.state.engine) as session:
        return session.get(Part, uuid.UUID(str(part_id)))


def week_id_of_part(client: TestClient, part_id: str) -> uuid.UUID:
    return part_row(client, part_id).week_id


def thread_messages(client: TestClient, part_id: str) -> list[BaseMessage]:
    """The LangGraph thread of the part's week: every saved message, oldest first."""
    thread_id = part_row(client, part_id).langgraph_thread_id
    state = client.app.state.graph.get_state({"configurable": {"thread_id": thread_id}})
    return list(state.values.get("messages", []))


def risk_levels(client: TestClient) -> list[str]:
    with Session(client.app.state.engine) as session:
        return sorted(session.scalars(select(RiskAlert.level)))


def week_rows(client: TestClient, user_id: uuid.UUID) -> list[Week]:
    with Session(client.app.state.engine) as session:
        return list(session.scalars(select(Week).where(Week.user_id == user_id)))
