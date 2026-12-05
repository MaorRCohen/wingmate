"""The client that tells insight-service about paused parts. No network: httpx.MockTransport."""

import json
import uuid

import httpx
import pytest

from app.insight_client import InsightClient, InsightUnavailable

INTERNAL_TOKEN = "synthetic-internal-token-for-tests-only"  # test value only, never a real secret


def _client(handler, monkeypatch) -> InsightClient:
    monkeypatch.setenv("INTERNAL_TOKEN", INTERNAL_TOKEN)
    return InsightClient("http://insight.test", transport=httpx.MockTransport(handler))


def test_part_paused_posts_the_ids_with_the_internal_token(monkeypatch):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(204)

    user_id, part_id, week_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    _client(handler, monkeypatch).part_paused(user_id=user_id, part_id=part_id, week_id=week_id)

    (request,) = seen
    assert request.method == "POST"
    assert request.url.path == "/internal/parts/paused"
    assert request.headers["X-Internal-Token"] == INTERNAL_TOKEN
    assert json.loads(request.content) == {
        "user_id": str(user_id),
        "part_id": str(part_id),
        "week_id": str(week_id),
    }


def test_part_paused_raises_when_insight_refuses(monkeypatch):
    client = _client(lambda request: httpx.Response(500), monkeypatch)

    with pytest.raises(httpx.HTTPStatusError):
        client.part_paused(user_id=uuid.uuid4(), part_id=uuid.uuid4(), week_id=uuid.uuid4())


def test_delete_user_sends_the_delete_with_the_token_and_the_timeout(monkeypatch):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(204)

    user_id = uuid.uuid4()
    _client(handler, monkeypatch).delete_user(user_id, timeout_s=3.0)

    (request,) = seen
    assert request.method == "DELETE"
    assert request.url.path == f"/internal/users/{user_id}"
    assert request.headers["X-Internal-Token"] == INTERNAL_TOKEN
    assert request.extensions["timeout"]["read"] == 3.0


@pytest.mark.parametrize(
    "outcome",
    [
        httpx.ReadTimeout("synthetic timeout"),
        httpx.ConnectError("synthetic outage"),
        httpx.Response(500),
        httpx.Response(404),
    ],
    ids=["timeout", "unreachable", "server-error", "refused"],
)
def test_delete_user_raises_unless_insight_service_says_204(monkeypatch, outcome):
    def handler(request: httpx.Request) -> httpx.Response:
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    client = _client(handler, monkeypatch)

    with pytest.raises(InsightUnavailable):
        client.delete_user(uuid.uuid4(), timeout_s=3.0)
