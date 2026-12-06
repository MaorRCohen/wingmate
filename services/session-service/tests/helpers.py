"""Shared test helpers. Synthetic persona "Noa" only: no real personal data anywhere."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from langchain_core.messages import BaseMessage
from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from starlette.responses import Response

from app.budget import Budget
from app.db import SCHEMA, Citation, Part, RiskAlert, User, Week
from app.memories import NewFact
from app.safety.classifier import Level
from fakes import FakeClassifier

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


def talk_on(client: TestClient, clock: FakeClock, part_id: str, messages: int) -> list[dict]:
    """Sends a message every 3 minutes, `messages` times. Returns each reply's body.

    After the part's first message, 14 of these leave 8 minutes of the week's 50."""
    bodies = []
    for _ in range(messages):
        clock.advance(timedelta(minutes=3))
        bodies.append(send(client, part_id, "Still talking.").json())
    return bodies


def make_premium(client: TestClient, user_id: str) -> None:
    """Sets the demo flag that marks a user as Premium. There is no payment behind it."""
    with client.app.state.engine.begin() as connection:
        connection.execute(
            text(f'UPDATE {SCHEMA}."user" SET is_premium = true WHERE id = :id'),
            {"id": uuid.UUID(str(user_id))},
        )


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


def sign_in(client: TestClient, email: str = NOA_EMAIL) -> None:
    response = client.post("/auth/login", json={"email": email, "password": NOA_PASSWORD})
    assert response.status_code == 200, response.text


def begin_deleting(client: TestClient, user_id: str) -> None:
    """Puts the account into the deleting state, as DELETE /me does first."""
    with Session(client.app.state.engine) as session:
        session.get(User, uuid.UUID(str(user_id))).deleting_at = NOW
        session.commit()


def seed_noa(client: TestClient, clock: FakeClock, classifier: FakeClassifier) -> dict[str, Any]:
    """Noa, signed in, with data in every service table: two weeks (two threads), a risk alert,
    a memory and a citation. Returns her ids and the ids the isolation tests need."""
    user = signup(client).json()
    user_id = uuid.UUID(user["id"])
    first_part = start_part(client)
    send(client, first_part, "I moved to a new city last month.")
    clock.advance(timedelta(minutes=2))
    classifier.answer(Level.HISTORY)  # a history verdict leaves a risk alert, and the chat goes on
    send(client, first_part, "Sometimes I feel that nobody here notices me.")
    classifier.answer(Level.NONE)
    client.app.state.memories.write_facts(
        user_id, [NewFact(kind="feeling", text="Noa feels unnoticed in her new city")]
    )
    (memory,) = client.app.state.memories.list_for(user_id)
    with Session(client.app.state.engine) as session:
        session.add(
            Citation(
                part_id=uuid.UUID(first_part),
                kind="memory",
                memory_key=memory.key,
                created_at=clock(),
            )
        )
        session.commit()
    clock.advance(timedelta(days=7))  # the next week: its own row and its own thread
    sign_in(client)  # the session cookie lasts 7 days from when it was issued
    second_part = start_part(client)
    send(client, second_part, "Next week I want to walk more.")
    return {
        "user_id": user["id"],
        "part_id": first_part,
        "second_part_id": second_part,
        "week_id": str(week_id_of_part(client, first_part)),
        "memory_key": memory.key,
    }


def rows_mentioning(engine: Engine, needles: list[str]) -> dict[str, int]:
    """Every session table that still has a row mentioning one of the needles, with the row count.

    The whole row is cast to text, so every column is searched: ids, emails, store prefixes,
    checkpoint thread ids and blobs alike. An empty dict means nothing is left.
    """
    patterns = [f"%{needle}%" for needle in needles]
    found: dict[str, int] = {}
    with engine.connect() as connection:
        tables = connection.scalars(
            text(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = :schema AND table_type = 'BASE TABLE'"
            ),
            {"schema": SCHEMA},
        ).all()
        for table in tables:
            count = connection.execute(
                text(f'SELECT count(*) FROM {SCHEMA}."{table}" row WHERE row::text LIKE ANY(:p)'),
                {"p": patterns},
            ).scalar_one()
            if count:
                found[table] = count
    return found
