"""Account delete (DELETE /me): its steps, its refusals, and that nothing is left.

Synthetic persona "Noa" only.

knowledge-service and insight-service are fakes here: no network. The database is real.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from typing import Any
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import HumanMessage
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db import User
from app.knowledge_client import KnowledgeUnavailable
from app.memories import NewFact
from fakes import FakeKnowledge, FakeSleep
from helpers import (
    NOA_EMAIL,
    NOA_PASSWORD,
    NOA_SECOND_EMAIL,
    assert_error_format,
    begin_deleting,
    part_row,
    rows_mentioning,
    set_cookie_attributes,
    sign_in,
    signup,
    start_part,
)

RETRY_MESSAGE = "Please try again in a moment"
DELETING_MESSAGE = "account is being deleted"
TIMEOUT_S = 10.0  # the default DELETE_TIMEOUT_S
SWEEP_DELAY_S = 30.0  # the default DELETE_SWEEP_DELAY_S
WRITE_TABLES = {"user", "week", "part", "risk_alert", "citation", "store", "checkpoints"}


def delete_me(client: TestClient, password: str = NOA_PASSWORD) -> Any:
    return client.request("DELETE", "/me", json={"password": password})


def stored_user(engine: Engine, user_id: str) -> User | None:
    with Session(engine) as session:
        return session.get(User, uuid.UUID(user_id))


def thread_ids(client: TestClient, *part_ids: str) -> list[str]:
    return [part_row(client, part_id).langgraph_thread_id for part_id in part_ids]


def test_deleting_the_account_leaves_nothing_behind(
    client: TestClient,
    engine: Engine,
    noa_data: dict[str, Any],
    knowledge: FakeKnowledge,
    insight: Mock,
):
    # Another user's data must survive: she shares the database and must not be touched.
    other = TestClient(client.app)
    other_user = signup(other, email=NOA_SECOND_EMAIL).json()
    start_part(other)
    client.app.state.memories.write_facts(
        uuid.UUID(other_user["id"]), [NewFact(kind="fact", text="Noa's neighbour likes tea")]
    )
    part_ids = [noa_data["part_id"], noa_data["second_part_id"]]
    needles = [
        noa_data["user_id"],
        NOA_EMAIL,
        noa_data["memory_key"],
        *part_ids,
        *thread_ids(client, *part_ids),
    ]
    before = rows_mentioning(engine, needles)
    assert WRITE_TABLES <= before.keys(), "the seeded data must reach every table"

    response = delete_me(client)

    assert response.status_code == 204
    assert rows_mentioning(engine, needles) == {}
    assert stored_user(engine, noa_data["user_id"]) is None
    assert knowledge.delete_requests == [(noa_data["user_id"], TIMEOUT_S)]
    insight.delete_user.assert_called_once_with(uuid.UUID(noa_data["user_id"]), timeout_s=TIMEOUT_S)
    assert stored_user(engine, other_user["id"]) is not None
    assert [m.text for m in client.app.state.memories.list_for(uuid.UUID(other_user["id"]))] == [
        "Noa's neighbour likes tea"
    ]


def test_when_knowledge_is_down_the_delete_waits_and_a_retry_finishes_it(
    client: TestClient,
    engine: Engine,
    noa_data: dict[str, Any],
    knowledge: FakeKnowledge,
    insight: Mock,
    sleep: FakeSleep,
):
    knowledge.fail_delete(KnowledgeUnavailable("synthetic outage"))

    response = delete_me(client)

    assert response.status_code == 503
    assert_error_format(response.json())
    assert sleep.calls == [], "no second sweep is scheduled for a delete that did not finish"
    assert response.json()["error"]["code"] == "service_unavailable"
    assert response.json()["error"]["message"] == RETRY_MESSAGE
    row = stored_user(engine, noa_data["user_id"])
    assert row is not None, "the user row must stay so a retry can find it"
    assert row.deleting_at is not None
    assert insight.delete_user.call_count == 1, "insight is asked even when knowledge fails"

    sign_in(client)  # Noa can still log in while her account is being deleted
    knowledge.recover()
    response = delete_me(client)

    assert response.status_code == 204
    assert stored_user(engine, noa_data["user_id"]) is None
    assert insight.delete_user.call_count == 2
    assert rows_mentioning(engine, [noa_data["user_id"]]) == {}


@pytest.mark.parametrize("slow", ["knowledge", "insight"])
def test_a_timeout_in_either_service_is_a_503_and_both_are_asked_once(
    client: TestClient,
    engine: Engine,
    noa_data: dict[str, Any],
    knowledge: FakeKnowledge,
    insight: Mock,
    slow: str,
):
    if slow == "knowledge":
        knowledge.fail_delete(httpx.ReadTimeout("synthetic timeout"))
    else:
        insight.delete_user.side_effect = httpx.ReadTimeout("synthetic timeout")

    response = delete_me(client)

    assert response.status_code == 503
    assert response.json()["error"]["message"] == RETRY_MESSAGE
    assert len(knowledge.delete_requests) == 1
    assert insight.delete_user.call_count == 1
    row = stored_user(engine, noa_data["user_id"])
    assert row is not None
    assert row.deleting_at is not None


def test_a_wrong_password_is_refused_and_nothing_changes(
    client: TestClient,
    engine: Engine,
    noa_data: dict[str, Any],
    knowledge: FakeKnowledge,
    insight: Mock,
):
    response = delete_me(client, password="not-noas-password")

    assert response.status_code == 401
    assert_error_format(response.json())
    row = stored_user(engine, noa_data["user_id"])
    assert row is not None
    assert row.deleting_at is None
    assert knowledge.delete_requests == []
    insight.delete_user.assert_not_called()


def test_a_successful_delete_clears_the_session_cookie(
    client: TestClient, noa_data: dict[str, Any]
):
    response = delete_me(client)

    assert response.status_code == 204
    assert "max-age=0" in set_cookie_attributes(response)
    assert client.get("/me").status_code == 401


def test_the_delete_needs_a_session(client: TestClient):
    response = client.request("DELETE", "/me", json={"password": NOA_PASSWORD})

    assert response.status_code == 401
    assert_error_format(response.json())


# Each write, built from Noa's ids: (method, path, json body).
WriteRequest = Callable[[dict[str, Any]], tuple[str, str, Any]]
WRITES = [
    pytest.param(lambda ids: ("POST", "/parts", None), id="start-part"),
    pytest.param(lambda ids: ("POST", f"/parts/{ids['part_id']}/pause", None), id="pause"),
    pytest.param(
        lambda ids: ("POST", "/chat", {"part_id": ids["part_id"], "message": "Synthetic message."}),
        id="chat",
    ),
    pytest.param(
        lambda ids: ("POST", "/safety/check-in", {"part_id": ids["part_id"], "score": 8}),
        id="check-in",
    ),
    pytest.param(
        lambda ids: ("POST", "/questionnaire/answers", {"question_id": 1, "text": "Synthetic."}),
        id="answer",
    ),
    pytest.param(
        lambda ids: ("PATCH", f"/memories/{ids['memory_key']}", {"text": "Synthetic edit."}),
        id="edit-memory",
    ),
    pytest.param(
        lambda ids: ("DELETE", f"/memories/{ids['memory_key']}", None), id="delete-memory"
    ),
    pytest.param(
        lambda ids: ("DELETE", f"/history/weeks/{ids['week_id']}", None), id="delete-week"
    ),
]


@pytest.mark.parametrize("write", WRITES)
def test_every_write_is_refused_while_the_account_is_being_deleted(
    client: TestClient,
    engine: Engine,
    noa_data: dict[str, Any],
    write: WriteRequest,
):
    begin_deleting(client, noa_data["user_id"])
    method, path, body = write(noa_data)

    response = client.request(method, path, json=body)

    assert response.status_code == 409
    assert_error_format(response.json())
    assert response.json()["error"]["code"] == "account_deleting"
    assert response.json()["error"]["message"] == DELETING_MESSAGE


def test_reads_still_work_while_the_account_is_being_deleted(
    client: TestClient, noa_data: dict[str, Any]
):
    begin_deleting(client, noa_data["user_id"])

    assert client.get("/me").status_code == 200
    assert client.get("/memories").status_code == 200
    assert client.get("/history/weeks").status_code == 200


def test_the_internal_memory_write_is_not_found_for_an_account_being_deleted(
    client: TestClient, internal: dict[str, str], noa_data: dict[str, Any]
):
    begin_deleting(client, noa_data["user_id"])
    fact = {"kind": "fact", "text": "Noa likes tea", "source_part_id": str(uuid.uuid4())}

    response = client.post(
        f"/internal/users/{noa_data['user_id']}/memories",
        json={"facts": [fact]},
        headers=internal,
    )

    assert response.status_code == 404
    assert_error_format(response.json())
    kept = client.app.state.memories.list_for(uuid.UUID(noa_data["user_id"]))
    assert "Noa likes tea" not in [memory.text for memory in kept]


def test_the_delete_settings_default_to_ten_and_thirty_seconds(client: TestClient):
    assert client.app.state.settings.delete_timeout_s == TIMEOUT_S
    assert client.app.state.settings.delete_sweep_delay_s == SWEEP_DELAY_S


def test_a_chat_and_an_insight_write_after_the_wipe_are_gone_after_the_second_sweep(
    client: TestClient,
    engine: Engine,
    noa_data: dict[str, Any],
    sleep: FakeSleep,
):
    """A request in flight at the wipe writes after it. Here the chat's graph writes its
    checkpoint to Noa's thread, and insight writes a fact, both during the sweep's delay.
    """
    user_id = noa_data["user_id"]
    part_ids = [noa_data["part_id"], noa_data["second_part_id"]]
    threads = thread_ids(client, *part_ids)
    needles = [user_id, NOA_EMAIL, noa_data["memory_key"], *part_ids, *threads]
    seen: dict[str, Any] = {}

    def requests_in_flight_finish() -> None:
        client.app.state.graph.invoke(
            {
                "messages": [HumanMessage(content="Sent just before the delete.")],
                "careful_mode": False,
                "user_id": user_id,
                "address_form": "p",  # the chat sets it on every message, as app.chat does
            },
            config={"configurable": {"thread_id": threads[0]}},
        )
        client.app.state.memories.write_facts(
            uuid.UUID(user_id), [NewFact(kind="fact", text="Noa said something late")]
        )
        seen["before_sweep"] = rows_mentioning(engine, needles)

    sleep.during = requests_in_flight_finish

    response = delete_me(client)

    assert response.status_code == 204
    assert sleep.calls == [SWEEP_DELAY_S]
    late = seen["before_sweep"].keys()
    assert {"checkpoints", "store"} <= late, "the late writes must land before the sweep"
    assert rows_mentioning(engine, needles) == {}


def test_a_failing_sweep_is_logged_and_never_raised(
    client: TestClient,
    engine: Engine,
    noa_data: dict[str, Any],
    sleep: FakeSleep,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    user_id = noa_data["user_id"]

    def checkpoints_break_during_the_sweep() -> None:
        def broken(thread_id: str) -> None:
            raise RuntimeError("synthetic checkpoint outage")

        monkeypatch.setattr(client.app.state.checkpointer, "delete_thread", broken)
        client.app.state.memories.write_facts(
            uuid.UUID(user_id), [NewFact(kind="fact", text="Noa said something late")]
        )

    sleep.during = checkpoints_break_during_the_sweep

    with caplog.at_level(logging.ERROR, logger="app.deletion"):
        response = delete_me(client)

    assert response.status_code == 204
    assert stored_user(engine, user_id) is None
    assert "checkpoints were not removed" in caplog.text
    assert "memories were not removed" not in caplog.text, "the memory sweep still runs"
    assert rows_mentioning(engine, [user_id]) == {}
