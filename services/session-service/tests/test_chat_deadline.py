"""The chat's hard time limit: a reply past CHAT_DEADLINE_S is a 503, and it writes nothing.

The model is held open with FakeChatModel.gate, so the reply cannot come in time. The deadline is
real time, because a hung provider call does not move the fake clock; each test sets a short one.
Synthetic persona "Noa" only.
"""

import threading
from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db import Week
from fakes import FakeChatModel
from helpers import (
    FakeClock,
    assert_error_format,
    part_row,
    rows_mentioning,
    send,
    signup,
    start_part,
    thread_messages,
)

SHORT_DEADLINE_S = 0.2
TOO_SLOW = "Taking too long, please try again"


def chat_state(client: TestClient, engine: Engine, part_id: str) -> dict[str, Any]:
    """Everything one message could change: the thread, the part, the week, and every row."""
    part = part_row(client, part_id)
    with Session(engine) as session:
        week = session.get(Week, part.week_id)
        week_state = (week.seconds_used, week.closed_at)
    return {
        "rows": rows_mentioning(engine, [part.langgraph_thread_id, part_id]),
        "part": (part.status, part.seconds, part.last_activity_at, part.crisis_since),
        "week": week_state,
        "messages": [message.content for message in thread_messages(client, part_id)],
    }


def test_a_reply_past_the_deadline_is_a_503_and_writes_nothing(
    client: TestClient, engine: Engine, clock: FakeClock, llm: FakeChatModel
):
    signup(client)
    part_id = start_part(client)
    assert send(client, part_id, "I moved to a new city last month.").status_code == 200
    clock.advance(timedelta(minutes=2))  # a counted message would add two minutes
    before = chat_state(client, engine, part_id)
    client.app.state.settings.chat_deadline_s = SHORT_DEADLINE_S
    llm.gate = threading.Event()  # the model does not answer until the test lets it

    response = send(client, part_id, "Sometimes I feel alone.")

    assert response.status_code == 503
    assert_error_format(response.json())
    assert response.json()["error"]["code"] == "service_unavailable"
    assert response.json()["error"]["message"] == TOO_SLOW
    assert chat_state(client, engine, part_id) == before

    llm.gate.set()  # the abandoned run now ends, as it would once its model call returns
    client.app.state.graph_pool.shutdown(wait=True)
    assert chat_state(client, engine, part_id) == before


def test_the_next_message_is_written_as_if_the_missed_one_never_happened(
    client: TestClient, engine: Engine, clock: FakeClock, llm: FakeChatModel
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "I moved to a new city last month.")
    client.app.state.settings.chat_deadline_s = SHORT_DEADLINE_S
    llm.gate = threading.Event()
    assert send(client, part_id, "Sometimes I feel alone.").status_code == 503

    llm.gate.set()
    client.app.state.settings.chat_deadline_s = 5.0
    response = send(client, part_id, "Next week I want to walk more.")

    assert response.status_code == 200
    user_turns = [m.content for m in thread_messages(client, part_id) if m.type == "human"]
    assert user_turns == ["I moved to a new city last month.", "Next week I want to walk more."]
