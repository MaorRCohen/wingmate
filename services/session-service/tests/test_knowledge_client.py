"""The client that asks knowledge-service for research and answers. No network: MockTransport."""

import json

import httpx
import pytest

from app.knowledge_client import KnowledgeClient

INTERNAL_TOKEN = "synthetic-internal-token-for-tests-only"  # test value only, never a real secret
USER_ID = "7f5e3c2a-0000-4000-8000-000000000001"  # a synthetic user id for Noa


def _client(handler, monkeypatch) -> KnowledgeClient:
    monkeypatch.setenv("INTERNAL_TOKEN", INTERNAL_TOKEN)
    return KnowledgeClient("http://knowledge.test", transport=httpx.MockTransport(handler))


def test_search_posts_the_query_with_the_internal_token_and_parses_the_hits(monkeypatch):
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

    hits = _client(handler, monkeypatch).search("I moved here last month", k=6)

    (request,) = seen
    assert request.method == "POST"
    assert request.url.path == "/research/search"
    assert request.headers["X-Internal-Token"] == INTERNAL_TOKEN
    assert json.loads(request.content) == {"query": "I moved here last month", "k": 6}
    (hit,) = hits
    assert (hit.id, hit.title, hit.evidence_level, hit.score) == (4, "Synthetic study", "rct", 0.42)
    assert hit.chunk_text == "Synthetic excerpt."


def test_answers_reads_the_users_answers_and_their_findings(monkeypatch):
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
    assert (answer.id, answer.question_id, answer.text) == (9, 1, "Synthetic answer.")
    assert answer.findings[0].research_doc_id == 4
    assert answer.findings[0].finding == "Synthetic finding."


def test_a_refusal_from_knowledge_service_raises(monkeypatch):
    client = _client(lambda request: httpx.Response(500), monkeypatch)

    with pytest.raises(httpx.HTTPStatusError):
        client.search("anything", k=3)
    with pytest.raises(httpx.HTTPStatusError):
        client.answers(USER_ID)
