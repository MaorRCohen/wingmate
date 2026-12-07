"""session-service's calls to insight-service for the next talk and the task report: paths, the
internal token, the short timeout, and what a failure means. No network: a mock transport.
Synthetic data only (persona "Noa").
"""

import json
import uuid

import httpx
import pytest

from app.insight_client import InsightClient, InsightUnavailable
from helpers import TEST_INTERNAL_TOKEN

BASE = "http://insight-service:8000"
USER = uuid.UUID("00000000-0000-4000-8000-00000000a001")
WEEK = uuid.UUID("00000000-0000-4000-8000-00000000b001")


@pytest.fixture(autouse=True)
def server_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTERNAL_TOKEN", TEST_INTERNAL_TOKEN)


def client_with(handler) -> InsightClient:
    return InsightClient(BASE, transport=httpx.MockTransport(handler))


def test_latest_is_read_with_the_token_and_the_short_timeout():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"part": None, "task": None})

    body = client_with(handler).latest(USER, timeout_s=2.0)

    assert body == {"part": None, "task": None}
    assert seen[0].method == "GET"
    assert seen[0].url.path == f"/internal/users/{USER}/latest"
    assert seen[0].headers["X-Internal-Token"] == TEST_INTERNAL_TOKEN
    assert seen[0].extensions["timeout"]["read"] == 2.0


def test_a_latest_answer_that_is_not_an_object_is_unavailable():
    client = client_with(lambda request: httpx.Response(200, json=["not", "an", "object"]))

    with pytest.raises(InsightUnavailable):
        client.latest(USER, timeout_s=2.0)


@pytest.mark.parametrize("status", [404, 503])
def test_a_latest_error_answer_is_unavailable(status: int):
    client = client_with(lambda request: httpx.Response(status, json={}))

    with pytest.raises(InsightUnavailable):
        client.latest(USER, timeout_s=2.0)


def test_a_connection_failure_on_latest_is_unavailable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("synthetic timeout", request=request)

    client = client_with(handler)

    with pytest.raises(InsightUnavailable):
        client.latest(USER, timeout_s=2.0)


def test_the_task_report_is_patched_with_the_status_and_the_users_words():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(204)

    client_with(handler).report_task(
        week_id=WEEK, status="done", user_report="Synthetic: it helped."
    )

    assert seen[0].method == "PATCH"
    assert seen[0].url.path == f"/internal/weeks/{WEEK}/task"
    assert seen[0].headers["X-Internal-Token"] == TEST_INTERNAL_TOKEN
    assert json.loads(seen[0].read()) == {"status": "done", "user_report": "Synthetic: it helped."}


def test_a_task_report_without_a_task_is_unavailable():
    client = client_with(lambda request: httpx.Response(404, json={}))

    with pytest.raises(InsightUnavailable):
        client.report_task(week_id=WEEK, status="skipped", user_report=None)
