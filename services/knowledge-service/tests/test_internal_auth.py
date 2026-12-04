"""Every knowledge-service route needs the internal token, except /health. Synthetic user "Noa"."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from helpers import TEST_INTERNAL_TOKEN, assert_error_format

USER_ID = "noa"
PROTECTED_ROUTES = [
    ("GET", "/questions", None),
    ("POST", "/answers", {"user_id": USER_ID, "question_id": 1, "text": "Synthetic answer."}),
    ("GET", f"/users/{USER_ID}/questionnaire", None),
    ("POST", "/research/search", {"query": "daily routines", "k": 2}),
    ("DELETE", f"/users/{USER_ID}", None),
]


@pytest.mark.parametrize("method, path, payload", PROTECTED_ROUTES)
def test_a_request_without_the_token_gets_a_404(
    app: FastAPI, method: str, path: str, payload: dict | None
):
    response = TestClient(app).request(method, path, json=payload)

    assert response.status_code == 404
    assert_error_format(response.json())
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize("method, path, payload", PROTECTED_ROUTES)
def test_a_wrong_token_gets_a_404(app: FastAPI, method: str, path: str, payload: dict | None):
    wrong = {"X-Internal-Token": "synthetic-wrong-token"}

    response = TestClient(app, headers=wrong).request(method, path, json=payload)

    assert response.status_code == 404


@pytest.mark.parametrize("method, path, payload", PROTECTED_ROUTES)
def test_the_right_token_gets_through(
    client: TestClient, method: str, path: str, payload: dict | None
):
    response = client.request(method, path, json=payload)

    assert response.status_code in {200, 201, 204}


def test_a_missing_token_looks_like_an_unknown_route(app: FastAPI):
    client = TestClient(app)

    unknown = client.get("/no-such-route").json()["error"]
    protected = client.get("/questions").json()["error"]

    assert (protected["code"], protected["message"]) == (unknown["code"], unknown["message"])


def test_no_token_is_refused_even_when_the_server_has_none_set(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
):
    # Fail closed: with INTERNAL_TOKEN unset, nothing internal is reachable, not even with a token.
    monkeypatch.delenv("INTERNAL_TOKEN")

    response = TestClient(app, headers={"X-Internal-Token": TEST_INTERNAL_TOKEN}).get("/questions")

    assert response.status_code == 404


def test_health_needs_no_token(app: FastAPI):
    response = TestClient(app).get("/health")

    assert response.status_code == 200
