"""The questionnaire proxy: session-service relays knowledge-service as it is. Synthetic "Noa" only.

knowledge-service is a stub behind a real KnowledgeClient (MockTransport), so each test sees the
exact request that would leave the service and sets the exact answer that comes back.
"""

import json
from collections.abc import Iterator

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine

from app.factory import create_session_app
from app.insight_client import InsightClient
from app.knowledge_client import KnowledgeClient
from app.safety.classifier import Classifier
from app.settings import Settings
from fakes import FakeChatModel, FakeEmbeddings
from helpers import ERROR_FIELDS, FakeClock, assert_error_format, signup

TEST_INTERNAL_TOKEN = "synthetic-internal-token-for-tests-only"  # test value only, never a secret
QUESTIONNAIRE = {
    "answered_count": 1,
    "next_question": None,
    "can_skip": False,
    "answers": [
        {
            "id": 9,
            "question_id": 1,
            "question_text": "Synthetic question?",
            "text": "Synthetic answer.",
            "findings": [],
        }
    ],
}


class KnowledgeStub:
    """Stands in for knowledge-service on the wire. Records each request; answers as set here."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.status = 200
        self.body: object = QUESTIONNAIRE
        self.error: Exception | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return httpx.Response(self.status, json=self.body)


@pytest.fixture
def stub() -> KnowledgeStub:
    return KnowledgeStub()


@pytest.fixture
def proxied(
    engine: Engine,
    settings: Settings,
    clock: FakeClock,
    insight: InsightClient,
    llm: FakeChatModel,
    classifier: Classifier,
    stub: KnowledgeStub,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    monkeypatch.setenv("INTERNAL_TOKEN", TEST_INTERNAL_TOKEN)
    knowledge = KnowledgeClient("http://knowledge.test", transport=httpx.MockTransport(stub))
    app = create_session_app(
        engine=engine,
        settings=settings,
        clock=clock,
        insight=insight,
        knowledge=knowledge,
        llm=llm,
        classifier=classifier,
        embeddings=FakeEmbeddings(),
    )
    with TestClient(app) as client:
        yield client


def test_get_questionnaire_is_passed_through_as_it_is(proxied: TestClient, stub: KnowledgeStub):
    user = signup(proxied).json()

    response = proxied.get("/questionnaire")

    assert response.status_code == 200
    assert response.json() == QUESTIONNAIRE
    (request,) = stub.requests
    assert request.method == "GET"
    assert request.url.path == f"/users/{user['id']}/questionnaire"
    assert request.headers["X-Internal-Token"] == TEST_INTERNAL_TOKEN


def test_save_answer_is_posted_for_the_signed_in_user_and_answered_as_it_is(
    proxied: TestClient, stub: KnowledgeStub
):
    user = signup(proxied).json()
    saved = {"id": 3, "user_id": user["id"], "question_id": 1, "text": "Synthetic answer."}
    stub.status, stub.body = 201, saved

    response = proxied.post(
        "/questionnaire/answers", json={"question_id": 1, "text": "Synthetic answer."}
    )

    assert response.status_code == 201
    assert response.json() == saved
    (request,) = stub.requests
    assert request.method == "POST"
    assert request.url.path == "/answers"
    assert request.headers["X-Internal-Token"] == TEST_INTERNAL_TOKEN
    assert json.loads(request.content) == {
        "user_id": user["id"],
        "question_id": 1,
        "text": "Synthetic answer.",
    }


def test_knowledge_services_own_error_status_and_body_are_passed_through(
    proxied: TestClient, stub: KnowledgeStub
):
    signup(proxied)
    unknown_question = {"error": {"code": "not_found", "message": "Question 99 not found"}}
    stub.status, stub.body = 404, unknown_question

    response = proxied.post("/questionnaire/answers", json={"question_id": 99, "text": "Hi."})

    assert response.status_code == 404
    assert response.json() == unknown_question


def test_a_user_id_in_the_body_is_rejected_and_nothing_is_sent(
    proxied: TestClient, stub: KnowledgeStub
):
    signup(proxied)

    response = proxied.post(
        "/questionnaire/answers",
        json={"user_id": "someone-else", "question_id": 1, "text": "Synthetic answer."},
    )

    assert response.status_code == 422
    assert_error_format(response.json())
    assert stub.requests == []


def test_the_user_is_always_the_signed_in_one_never_a_query_value(
    proxied: TestClient, stub: KnowledgeStub
):
    user = signup(proxied).json()

    proxied.get("/questionnaire", params={"user_id": "someone-else"})

    (request,) = stub.requests
    assert request.url.path == f"/users/{user['id']}/questionnaire"


def test_no_session_means_401_and_nothing_is_sent(proxied: TestClient, stub: KnowledgeStub):
    signup(proxied)
    proxied.cookies.clear()

    get_response = proxied.get("/questionnaire")
    post_response = proxied.post("/questionnaire/answers", json={"question_id": 1, "text": "Hi."})

    assert get_response.status_code == 401
    assert post_response.status_code == 401
    assert stub.requests == []


def test_knowledge_service_down_gives_503_in_the_standard_format(
    proxied: TestClient, stub: KnowledgeStub
):
    signup(proxied)
    stub.error = httpx.ConnectError("synthetic outage")

    get_response = proxied.get("/questionnaire")
    post_response = proxied.post("/questionnaire/answers", json={"question_id": 1, "text": "Hi."})

    for response in (get_response, post_response):
        assert response.status_code == 503
        body = response.json()
        assert_error_format(body)
        assert set(body["error"]) == ERROR_FIELDS
        assert body["error"]["code"] == "service_unavailable"
        assert body["error"]["request_id"] == response.headers["X-Request-ID"]


def test_a_server_error_from_knowledge_service_also_gives_503(
    proxied: TestClient, stub: KnowledgeStub
):
    signup(proxied)
    stub.status, stub.body = 500, {"error": {"code": "internal_error"}}

    response = proxied.get("/questionnaire")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"


@pytest.mark.parametrize("form", ["m", "f", "p"])
def test_get_questionnaire_asks_knowledge_for_the_users_address_form(
    proxied: TestClient, stub: KnowledgeStub, form: str
):
    signup(proxied, address_form=form)

    response = proxied.get("/questionnaire")

    assert response.status_code == 200
    (request,) = stub.requests
    assert request.url.params["form"] == form


def test_the_questionnaire_follows_a_change_of_address_form_in_settings(
    proxied: TestClient, stub: KnowledgeStub
):
    signup(proxied)  # the default: plural

    assert proxied.patch("/me/preferences", json={"address_form": "f"}).status_code == 200
    proxied.get("/questionnaire")

    (request,) = stub.requests
    assert request.url.params["form"] == "f"


# The five required questions, answered in a shuffled order. session-service never imposes an order:
# each answer is relayed as it comes, and knowledge-service stores it by question id.
REQUIRED_IN_SHUFFLED_ORDER = [4, 1, 5, 2, 3]


def test_the_five_required_questions_can_be_answered_in_any_order(
    proxied: TestClient, stub: KnowledgeStub
):
    user = signup(proxied).json()
    stub.status = 201

    for question_id in REQUIRED_IN_SHUFFLED_ORDER:
        stub.body = {"id": question_id, "user_id": user["id"], "question_id": question_id}
        response = proxied.post(
            "/questionnaire/answers", json={"question_id": question_id, "text": "Synthetic answer."}
        )
        assert response.status_code == 201
        assert response.json()["question_id"] == question_id

    sent = [json.loads(request.content) for request in stub.requests]
    assert [body["question_id"] for body in sent] == REQUIRED_IN_SHUFFLED_ORDER
    assert {body["user_id"] for body in sent} == {user["id"]}


QUESTIONS = [
    {"id": 1, "order": 1, "text": "Synthetic question one?", "depth": "short", "is_required": True},
    {"id": 2, "order": 2, "text": "Synthetic question two?", "depth": "short", "is_required": True},
]


@pytest.mark.parametrize("form", ["m", "f", "p"])
def test_the_question_list_is_passed_through_in_the_users_address_form(
    proxied: TestClient, stub: KnowledgeStub, form: str
):
    signup(proxied, address_form=form)
    stub.body = QUESTIONS

    response = proxied.get("/questionnaire/questions")

    assert response.status_code == 200
    assert response.json() == QUESTIONS
    (request,) = stub.requests
    assert request.method == "GET"
    assert request.url.path == "/questions"
    assert request.url.params["form"] == form
    assert request.headers["X-Internal-Token"] == TEST_INTERNAL_TOKEN


def test_the_question_list_needs_a_session_and_reports_an_outage_as_503(
    proxied: TestClient, stub: KnowledgeStub
):
    assert proxied.get("/questionnaire/questions").status_code == 401
    assert stub.requests == []

    signup(proxied)
    stub.error = httpx.ConnectError("synthetic outage")
    response = proxied.get("/questionnaire/questions")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
