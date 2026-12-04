"""DELETE /internal/users/{id}: account delete reaches insight-service here. Synthetic data only."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app

TOKEN = "synthetic-internal-token-for-tests-only"  # test value only, never a real secret
ROUTE = "/internal/users/{user_id}"
ERROR_FIELDS = {"code", "message", "request_id"}


@pytest.fixture
def token(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    monkeypatch.setenv("INTERNAL_TOKEN", TOKEN)
    return {"X-Internal-Token": TOKEN}


def test_delete_with_the_token_answers_204_with_no_body(token: dict[str, str]):
    response = TestClient(app).delete(ROUTE.format(user_id=uuid.uuid4()), headers=token)

    assert response.status_code == 204
    assert response.content == b""


def test_deleting_an_unknown_user_is_a_204_every_time(token: dict[str, str]):
    client = TestClient(app)
    user_id = ROUTE.format(user_id=uuid.uuid4())

    first = client.delete(user_id, headers=token)
    second = client.delete(user_id, headers=token)

    assert first.status_code == 204
    assert second.status_code == 204


@pytest.mark.parametrize("headers", [{}, {"X-Internal-Token": "synthetic-wrong-token"}])
def test_a_missing_or_wrong_token_is_a_structured_404(
    token: dict[str, str], headers: dict[str, str]
):
    response = TestClient(app).delete(ROUTE.format(user_id=uuid.uuid4()), headers=headers)

    assert response.status_code == 404
    assert set(response.json()["error"]) == ERROR_FIELDS
    assert response.json()["error"]["code"] == "not_found"


def test_no_token_is_refused_when_the_server_has_none_set(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("INTERNAL_TOKEN", raising=False)

    response = TestClient(app).delete(
        ROUTE.format(user_id=uuid.uuid4()), headers={"X-Internal-Token": ""}
    )

    assert response.status_code == 404


def test_the_internal_routes_are_hidden_from_swagger():
    paths = TestClient(app).get("/openapi.json").json()["paths"]

    assert not any(path.startswith("/internal") for path in paths)
