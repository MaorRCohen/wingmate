from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine

from app.factory import create_session_app
from app.settings import Settings
from fakes import FakeChatModel, FakeClassifier, FakeEmbeddings, FakeKnowledge
from helpers import (
    TEST_JWT_SECRET,
    FakeClock,
    set_cookie_attributes,
    signup,
)

SEVEN_DAYS_IN_SECONDS = 7 * 24 * 60 * 60


def test_session_cookie_is_httponly_lax_seven_days_and_not_secure_by_default(client: TestClient):
    response = signup(client)

    attributes = set_cookie_attributes(response)
    assert "httponly" in attributes
    assert "samesite=lax" in attributes
    assert f"max-age={SEVEN_DAYS_IN_SECONDS}" in attributes
    assert "path=/" in attributes
    assert "secure" not in attributes


def test_session_cookie_is_secure_when_cookie_secure_is_on(
    engine: Engine,
    clock: FakeClock,
    insight: Mock,
    knowledge: FakeKnowledge,
    llm: FakeChatModel,
    classifier: FakeClassifier,
):
    secure_app: FastAPI = create_session_app(
        engine=engine,
        settings=Settings(jwt_secret=TEST_JWT_SECRET, cookie_secure=True),
        clock=clock,
        insight=insight,
        knowledge=knowledge,
        llm=llm,
        classifier=classifier,
        embeddings=FakeEmbeddings(),
    )
    with TestClient(secure_app) as client:
        response = signup(client)

    assert "secure" in set_cookie_attributes(response)


def test_logout_clears_the_cookie_and_returns_204(client: TestClient):
    signup(client)

    response = client.post("/auth/logout")

    assert response.status_code == 204
    assert response.content == b""
    assert "max-age=0" in set_cookie_attributes(response)
    assert client.get("/me").status_code == 401


def test_logout_without_a_session_is_still_204(client: TestClient):
    assert client.post("/auth/logout").status_code == 204
