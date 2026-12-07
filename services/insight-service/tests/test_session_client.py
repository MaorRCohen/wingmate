"""insight-service's calls to session-service: paths, the internal token, and what a failure means.

httpx's mock transport answers the calls, so no network is used. Synthetic data only ("Noa").
"""

import json
import uuid
from datetime import UTC, datetime

import httpx
import pytest
from app.session_client import (
    FactIn,
    PausedPart,
    ReminderCandidate,
    SessionClient,
    SessionUnavailable,
)
from helpers import (
    NOW,
    TEST_INTERNAL_TOKEN,
    USER_ID,
    WEEK_ID,
    app_replies,
    transcript_of,
    user_says,
)

BASE = "http://session-service:8000"


def client_with(handler) -> SessionClient:
    return SessionClient(BASE, timeout_s=5.0, transport=httpx.MockTransport(handler))


def test_the_transcript_is_read_with_the_token_and_parsed():
    part_id = uuid.uuid4()
    body = transcript_of(
        [user_says("Synthetic one.", reaction="no_help"), app_replies("Synthetic.", ((3, "Card"),))]
    ).model_dump(mode="json")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["X-Internal-Token"] == TEST_INTERNAL_TOKEN
        assert request.url.path == f"/internal/parts/{part_id}/transcript"
        return httpx.Response(200, json=body)

    transcript = client_with(handler).transcript(part_id)

    assert transcript.user_id == USER_ID
    assert transcript.messages[0].reaction == "no_help"
    assert transcript.messages[1].cited_cards[0].title == "Card"


def test_the_paused_parts_are_asked_for_since_a_time():
    since = datetime(2026, 11, 23, 9, 0, tzinfo=UTC)
    part_id = uuid.uuid4()

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/internal/parts/paused"
        assert request.url.params["since"] == since.isoformat()
        return httpx.Response(
            200,
            json=[{"user_id": str(USER_ID), "part_id": str(part_id), "week_id": str(WEEK_ID)}],
        )

    parts = client_with(handler).paused_parts(since)

    assert parts == [PausedPart(user_id=USER_ID, part_id=part_id, week_id=WEEK_ID)]


def test_facts_are_posted_with_their_kind_source_and_part():
    part_id = uuid.uuid4()
    facts = [
        FactIn(kind="preference", text="עזר לה: Card", source_part_id=part_id),
        FactIn(kind="fact", text="Synthetic tip", source_part_id=part_id, source="user"),
    ]
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == f"/internal/users/{USER_ID}/memories"
        assert request.headers["X-Internal-Token"] == TEST_INTERNAL_TOKEN
        seen.append(request.read().decode())
        return httpx.Response(204)

    client_with(handler).write_facts(USER_ID, facts)

    body = json.loads(seen[0])
    assert body == {
        "facts": [
            {
                "kind": "preference",
                "text": "עזר לה: Card",
                "source_part_id": str(part_id),
                "source": "conversation",
            },
            {
                "kind": "fact",
                "text": "Synthetic tip",
                "source_part_id": str(part_id),
                "source": "user",
            },
        ]
    }


@pytest.mark.parametrize("status", [404, 503])
def test_an_error_answer_to_the_transcript_is_session_unavailable(status: int):
    client = client_with(lambda request: httpx.Response(status, json={}))

    with pytest.raises(SessionUnavailable):
        client.transcript(uuid.uuid4())


@pytest.mark.parametrize("status", [404, 503])
def test_an_error_answer_to_the_memory_write_is_session_unavailable(status: int):
    client = client_with(lambda request: httpx.Response(status, json={}))
    fact = FactIn(kind="fact", text="x", source_part_id=uuid.uuid4())

    with pytest.raises(SessionUnavailable):
        client.write_facts(USER_ID, [fact])


def test_a_connection_error_is_session_unavailable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("synthetic network failure", request=request)

    client = client_with(handler)

    with pytest.raises(SessionUnavailable):
        client.paused_parts(NOW)


def test_the_reminder_candidates_are_read_with_the_token_and_parsed():
    body = [
        {
            "user_id": str(USER_ID),
            "registered_at": "2026-12-01T10:00:00+00:00",
            "last_conversation_at": None,
            "minutes_left": 42,
            "next_reset_at": "2026-12-09T22:00:00+00:00",
        }
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["X-Internal-Token"] == TEST_INTERNAL_TOKEN
        assert request.url.path == "/internal/reminder-candidates"
        return httpx.Response(200, json=body)

    (candidate,) = client_with(handler).reminder_candidates()

    assert candidate == ReminderCandidate(
        user_id=USER_ID,
        registered_at=datetime(2026, 12, 1, 10, 0, tzinfo=UTC),
        last_conversation_at=None,
        minutes_left=42,
        next_reset_at=datetime(2026, 12, 9, 22, 0, tzinfo=UTC),
    )


def test_a_users_address_is_read_at_send_time_with_the_token_and_its_purpose():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["X-Internal-Token"] == TEST_INTERNAL_TOKEN
        assert request.url.path == f"/internal/users/{USER_ID}/email"
        assert request.url.params["purpose"] == "reminder"
        return httpx.Response(200, json={"email": "noa@example.com"})

    assert client_with(handler).user_email(USER_ID, purpose="reminder") == "noa@example.com"


def test_the_reminder_is_the_default_purpose_for_an_address():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["purpose"] == "reminder"
        return httpx.Response(200, json={"email": "noa@example.com"})

    assert client_with(handler).user_email(USER_ID) == "noa@example.com"


def test_no_address_for_a_user_is_none_not_an_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": {"code": "not_found"}})

    assert client_with(handler).user_email(USER_ID) is None


def test_an_address_call_that_fails_is_session_unavailable():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={})

    client = client_with(handler)

    with pytest.raises(SessionUnavailable):
        client.user_email(USER_ID)
