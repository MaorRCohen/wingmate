"""The client that asks knowledge-service for research and answers. No network: MockTransport."""

import json

import httpx
import pytest

from app.knowledge_client import KnowledgeClient, KnowledgeUnavailable

INTERNAL_TOKEN = "synthetic-internal-token-for-tests-only"  # test value only, never a real secret
USER_ID = "7f5e3c2a-0000-4000-8000-000000000001"  # a synthetic user id for Noa


def _client(handler, monkeypatch) -> KnowledgeClient:
    monkeypatch.setenv("INTERNAL_TOKEN", INTERNAL_TOKEN)
    return KnowledgeClient("http://knowledge.test", transport=httpx.MockTransport(handler))


def test_search_posts_the_query_and_user_with_the_internal_token_and_parses_the_hits(monkeypatch):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json=[
                {
                    "id": 4,
                    "title": "Synthetic study",
                    "publisher": "synthetic publisher",
                    "url": None,
                    "evidence_level": "rct",
                    "topic": "loneliness treatment",
                    "chunk_text": "Synthetic excerpt.",
                    "score": 0.42,
                }
            ],
        )

    hits = _client(handler, monkeypatch).search("I moved here last month", 6, USER_ID)

    (request,) = seen
    assert request.method == "POST"
    assert request.url.path == "/research/search"
    assert request.headers["X-Internal-Token"] == INTERNAL_TOKEN
    assert json.loads(request.content) == {
        "query": "I moved here last month",
        "k": 6,
        "user_id": USER_ID,
    }
    (hit,) = hits
    assert (hit.id, hit.title, hit.evidence_level, hit.score) == (4, "Synthetic study", "rct", 0.42)
    assert hit.chunk_text == "Synthetic excerpt."


def test_answers_reads_the_users_answers_in_their_own_words(monkeypatch):
    seen: list[httpx.Request] = []
    body = {
        "answered_count": 1,
        "next_question": None,
        "can_skip": False,
        "answers": [
            {
                "id": 9,
                "question_id": 1,
                "question_text": "Synthetic question?",
                "text": "Synthetic answer.",
                "findings": [
                    {
                        "research_doc_id": 4,
                        "title": "Synthetic study",
                        "publisher": "synthetic publisher",
                        "url": None,
                        "evidence_level": "rct",
                        "finding": "Synthetic finding.",
                    }
                ],
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=body)

    (answer,) = _client(handler, monkeypatch).answers(USER_ID)

    (request,) = seen
    assert request.method == "GET"
    assert request.url.path == f"/users/{USER_ID}/questionnaire"
    assert request.headers["X-Internal-Token"] == INTERNAL_TOKEN
    assert (answer.question_text, answer.text) == ("Synthetic question?", "Synthetic answer.")


def test_the_questionnaire_call_returns_knowledge_services_response_unchanged(monkeypatch):
    body = {"answered_count": 0, "next_question": None, "can_skip": False, "answers": []}
    client = _client(lambda request: httpx.Response(200, json=body), monkeypatch)

    response = client.questionnaire(USER_ID)

    assert response.status_code == 200
    assert response.json() == body


def test_save_answer_posts_the_user_question_and_text_with_the_internal_token(monkeypatch):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(201, json={"id": 1})

    response = _client(handler, monkeypatch).save_answer(USER_ID, 3, "Synthetic answer.")

    (request,) = seen
    assert request.method == "POST"
    assert request.url.path == "/answers"
    assert request.headers["X-Internal-Token"] == INTERNAL_TOKEN
    assert json.loads(request.content) == {
        "user_id": USER_ID,
        "question_id": 3,
        "text": "Synthetic answer.",
    }
    assert response.status_code == 201


def test_a_client_error_from_knowledge_service_is_not_an_outage(monkeypatch):
    client = _client(lambda request: httpx.Response(404, json={"error": {}}), monkeypatch)

    response = client.save_answer(USER_ID, 99, "Synthetic answer.")

    assert response.status_code == 404


def server_error(request: httpx.Request) -> httpx.Response:
    return httpx.Response(500)


def unreachable(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("synthetic outage")


@pytest.mark.parametrize(
    "handler", [server_error, unreachable], ids=["server-error", "unreachable"]
)
def test_an_outage_or_a_server_error_raises_knowledge_unavailable(handler, monkeypatch):
    client = _client(handler, monkeypatch)

    with pytest.raises(KnowledgeUnavailable):
        client.questionnaire(USER_ID)
    with pytest.raises(KnowledgeUnavailable):
        client.search("anything", 3, USER_ID)
    with pytest.raises(KnowledgeUnavailable):
        client.answers(USER_ID)


def test_delete_user_sends_the_delete_with_the_token_and_the_timeout(monkeypatch):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(204)

    _client(handler, monkeypatch).delete_user(USER_ID, timeout_s=3.0)

    (request,) = seen
    assert request.method == "DELETE"
    assert request.url.path == f"/users/{USER_ID}"
    assert request.headers["X-Internal-Token"] == INTERNAL_TOKEN
    assert request.extensions["timeout"]["read"] == 3.0


@pytest.mark.parametrize(
    "outcome",
    [
        httpx.ReadTimeout("synthetic timeout"),
        httpx.ConnectError("synthetic outage"),
        httpx.Response(500),
        httpx.Response(404),  # a refusal is not a success either
    ],
    ids=["timeout", "unreachable", "server-error", "refused"],
)
def test_delete_user_raises_unless_knowledge_service_says_204(monkeypatch, outcome):
    def handler(request: httpx.Request) -> httpx.Response:
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    client = _client(handler, monkeypatch)

    with pytest.raises(KnowledgeUnavailable):
        client.delete_user(USER_ID, timeout_s=3.0)


def test_search_sends_the_types_only_when_they_are_given(monkeypatch):
    # The break it would catch: an empty or omitted types list sent as a filter, so the search
    # would match no card at all; or the filter dropped when it is given.
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=[])

    client = _client(handler, monkeypatch)
    client.search("I moved here last month", 6, USER_ID, types=["understanding"])
    client.search("I moved here last month", 6, USER_ID)
    client.search("I moved here last month", 6, USER_ID, types=[])

    typed, omitted, empty = (json.loads(request.content) for request in seen)
    assert typed == {
        "query": "I moved here last month",
        "k": 6,
        "user_id": USER_ID,
        "types": ["understanding"],
    }
    assert omitted == {"query": "I moved here last month", "k": 6, "user_id": USER_ID}
    assert empty == omitted
