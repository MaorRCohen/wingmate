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


JOURNEY_BODY = {
    "weeks": [
        {
            "week_id": "11111111-1111-4111-8111-111111111111",
            "feelings": ["sadness", "hope"],
            "topics": ["Synthetic topic from Noa's talk"],
            "task": {"text": "Synthetic task: a short walk", "status": "open"},
        },
        {
            "week_id": "22222222-2222-4222-8222-222222222222",
            "feelings": [],
            "topics": [],
            "task": None,
        },
    ]
}


def test_journey_reads_the_weeks_with_the_token_and_the_timeout(monkeypatch):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=JOURNEY_BODY)

    user_id = uuid.uuid4()
    journey = _client(handler, monkeypatch).journey(user_id, timeout_s=3.0)

    (request,) = seen
    assert request.method == "GET"
    assert request.url.path == f"/internal/users/{user_id}/journey"
    assert request.headers["X-Internal-Token"] == INTERNAL_TOKEN
    assert [week.week_id for week in journey.weeks] == [
        uuid.UUID("11111111-1111-4111-8111-111111111111"),
        uuid.UUID("22222222-2222-4222-8222-222222222222"),
    ]
    assert journey.weeks[0].task.status == "open"
    assert journey.weeks[1].task is None


def _unreachable(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("synthetic outage")


@pytest.mark.parametrize(
    "handler",
    [
        lambda request: httpx.Response(500),
        lambda request: httpx.Response(200, text="not json"),
        lambda request: httpx.Response(200, json=["not", "an", "object"]),
        lambda request: httpx.Response(200, json={"weeks": [{"week_id": "not-a-uuid"}]}),
        lambda request: httpx.Response(200, json={"weeks": [{"feelings": []}]}),
        _unreachable,
    ],
)
def test_journey_is_unavailable_when_insight_fails_or_answers_something_else(monkeypatch, handler):
    client = _client(handler, monkeypatch)

    with pytest.raises(InsightUnavailable):
        client.journey(uuid.uuid4(), timeout_s=3.0)


def test_delete_week_sends_the_delete_with_the_token_and_the_timeout(monkeypatch):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(204)

    user_id, week_id = uuid.uuid4(), uuid.uuid4()
    _client(handler, monkeypatch).delete_week(user_id, week_id, timeout_s=4.0)

    (request,) = seen
    assert request.method == "DELETE"
    assert request.url.path == f"/internal/users/{user_id}/weeks/{week_id}"
    assert request.headers["X-Internal-Token"] == INTERNAL_TOKEN


def test_delete_week_raises_when_insight_refuses(monkeypatch):
    client = _client(lambda request: httpx.Response(503), monkeypatch)

    with pytest.raises(InsightUnavailable):
        client.delete_week(uuid.uuid4(), uuid.uuid4(), timeout_s=4.0)


def test_progress_email_posts_to_the_user_with_the_internal_token(monkeypatch):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(202)

    user_id = uuid.uuid4()
    _client(handler, monkeypatch).progress_email(user_id)

    (request,) = seen
    assert request.method == "POST"
    assert request.url.path == f"/internal/users/{user_id}/progress-email"
    assert request.headers["X-Internal-Token"] == INTERNAL_TOKEN


def test_progress_email_raises_when_insight_is_down(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    client = _client(handler, monkeypatch)
    user_id = uuid.uuid4()

    with pytest.raises(InsightUnavailable):
        client.progress_email(user_id)
