import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from wingmate_common import create_app, create_internal_router, internal_headers

TOKEN = "synthetic-internal-token"  # test value only, never a real secret
TOKEN_HEADER = "X-Internal-Token"
ERROR_FIELDS = {"code", "message", "request_id"}


@pytest.fixture
def internal_app() -> FastAPI:
    app = create_app("session-service")
    router = create_internal_router()

    @router.get("/ping")
    def ping() -> dict[str, str]:
        return {"status": "pong"}

    app.include_router(router)
    return app


@pytest.fixture
def client(internal_app: FastAPI) -> TestClient:
    return TestClient(internal_app)


def test_right_token_reaches_the_internal_route(client: TestClient, monkeypatch):
    monkeypatch.setenv("INTERNAL_TOKEN", TOKEN)

    response = client.get("/internal/ping", headers={TOKEN_HEADER: TOKEN})

    assert response.status_code == 200
    assert response.json() == {"status": "pong"}


@pytest.mark.parametrize(
    ("server_token", "headers"),
    [
        (TOKEN, {}),  # no token sent
        (TOKEN, {TOKEN_HEADER: ""}),  # empty token sent
        (TOKEN, {TOKEN_HEADER: "wrong-token"}),
        (TOKEN, {TOKEN_HEADER: TOKEN + "-extra"}),  # longer than the real token
        (None, {}),  # server token unset: fail closed
        (None, {TOKEN_HEADER: ""}),
        (None, {TOKEN_HEADER: TOKEN}),  # even a plausible token is refused
        ("", {}),  # server token empty: fail closed
        ("", {TOKEN_HEADER: ""}),  # empty must not match empty
    ],
)
def test_missing_or_wrong_token_gets_a_structured_404(
    client: TestClient, monkeypatch, server_token, headers
):
    if server_token is None:
        monkeypatch.delenv("INTERNAL_TOKEN", raising=False)
    else:
        monkeypatch.setenv("INTERNAL_TOKEN", server_token)

    response = client.get("/internal/ping", headers=headers)

    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == ERROR_FIELDS
    assert body["error"]["code"] == "not_found"
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]


def test_unset_server_token_logs_a_warning(client: TestClient, monkeypatch, caplog):
    monkeypatch.delenv("INTERNAL_TOKEN", raising=False)

    with caplog.at_level(logging.WARNING, logger="wingmate_common.internal"):
        client.get("/internal/ping")

    assert "INTERNAL_TOKEN" in caplog.text


def test_internal_routes_are_hidden_from_openapi(internal_app: FastAPI):
    paths = TestClient(internal_app).get("/openapi.json").json()["paths"]

    assert "/health" in paths
    assert not any(path.startswith("/internal") for path in paths)


def test_outgoing_headers_are_accepted_by_the_receiving_service(
    client: TestClient, monkeypatch
):
    monkeypatch.setenv("INTERNAL_TOKEN", TOKEN)

    response = client.get("/internal/ping", headers=internal_headers())

    assert response.status_code == 200


def test_outgoing_headers_carry_the_configured_token(monkeypatch):
    monkeypatch.setenv("INTERNAL_TOKEN", TOKEN)

    assert internal_headers() == {TOKEN_HEADER: TOKEN}


@pytest.mark.parametrize("token", [None, ""])
def test_outgoing_headers_refuse_to_send_without_a_token(monkeypatch, token):
    if token is None:
        monkeypatch.delenv("INTERNAL_TOKEN", raising=False)
    else:
        monkeypatch.setenv("INTERNAL_TOKEN", token)

    with pytest.raises(RuntimeError, match="INTERNAL_TOKEN"):
        internal_headers()
