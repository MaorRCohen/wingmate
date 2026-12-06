"""Shared test fixtures.

Tests run against a real Postgres given by TEST_DATABASE_URL (CI starts one as a service
container). The clock is always fake and nothing calls the network or Bedrock.

WARNING: each test drops the `session` schema of the database at TEST_DATABASE_URL.
Only point it at a throwaway database.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.budget import Budget
from app.db import SCHEMA, User, make_engine
from app.factory import create_session_app
from app.insight_client import InsightClient
from app.migrate import migrate
from app.safety.classifier import Level
from app.service import AccountService
from app.settings import Settings
from fakes import (
    FakeChatModel,
    FakeClassifier,
    FakeEmbeddings,
    FakeGuardrail,
    FakeKnowledge,
    FakeSleep,
)
from helpers import (
    NOA_BIRTH_DATE,
    NOA_EMAIL,
    NOA_PASSWORD,
    NOA_SECOND_EMAIL,
    NOW,
    TEST_INTERNAL_TOKEN,
    TEST_JWT_SECRET,
    FakeClock,
    seed_noa,
)


@pytest.fixture
def database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.fail("TEST_DATABASE_URL is not set. Point it at a throwaway Postgres.")
    return url


@pytest.fixture
def engine(database_url: str) -> Iterator[Engine]:
    # Every test starts from the schema the migrations build, as the server gets it.
    engine = make_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
    migrate(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(NOW)


@pytest.fixture
def settings() -> Settings:
    # The Bedrock Guardrail is off in tests: its id is a code default, so it is overridden here.
    return Settings(
        jwt_secret=TEST_JWT_SECRET,
        cookie_secure=False,
        guardrail_id="",
        guardrail_version="",
    )


@pytest.fixture
def insight() -> Mock:
    # Stands in for insight-service: no network. Tests set side_effect to simulate it being down.
    return Mock(spec=InsightClient)


@pytest.fixture
def llm() -> FakeChatModel:
    # Stands in for Bedrock's chat model. It records calls, so tests can check it was not used.
    return FakeChatModel()


@pytest.fixture
def classifier() -> FakeClassifier:
    # Stands in for the Bedrock safety classifier. By default every message is "none".
    return FakeClassifier(level=Level.NONE)


@pytest.fixture
def knowledge() -> FakeKnowledge:
    # Stands in for knowledge-service: no network. Empty unless a test adds research or answers.
    return FakeKnowledge()


@pytest.fixture
def guardrail() -> FakeGuardrail:
    # Stands in for the Bedrock guardrail: no network. It passes everything unless a test blocks
    # or fails it.
    return FakeGuardrail()


@pytest.fixture
def sleep() -> FakeSleep:
    # Stands in for time.sleep: the account delete's second sweep waits with it, and no test waits.
    return FakeSleep()


@pytest.fixture
def embeddings() -> FakeEmbeddings:
    # Stands in for the Bedrock embedding model. Deterministic, no network.
    return FakeEmbeddings()


@pytest.fixture
def internal(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    # The token for /internal calls, set in the environment as the server reads it.
    monkeypatch.setenv("INTERNAL_TOKEN", TEST_INTERNAL_TOKEN)
    return {"X-Internal-Token": TEST_INTERNAL_TOKEN}


@pytest.fixture
def app(
    engine: Engine,
    settings: Settings,
    clock: FakeClock,
    insight: Mock,
    knowledge: FakeKnowledge,
    llm: FakeChatModel,
    classifier: FakeClassifier,
    embeddings: FakeEmbeddings,
    sleep: FakeSleep,
    guardrail: FakeGuardrail,
) -> FastAPI:
    return create_session_app(
        engine=engine,
        settings=settings,
        clock=clock,
        insight=insight,
        knowledge=knowledge,
        llm=llm,
        classifier=classifier,
        embeddings=embeddings,
        sleep=sleep,
        guardrail=guardrail,
    )


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    # Entering the client runs the startup hook: LangGraph's own table setup, after the migrations.
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


@pytest.fixture
def budget(db: Session, clock: FakeClock, settings: Settings, insight: Mock) -> Budget:
    return Budget(db, clock, settings, insight)


@pytest.fixture
def noa(db: Session, clock: FakeClock) -> User:
    return AccountService(db, clock).sign_up(NOA_EMAIL, NOA_PASSWORD, NOA_BIRTH_DATE)


@pytest.fixture
def noa_second(db: Session, clock: FakeClock) -> User:
    return AccountService(db, clock).sign_up(NOA_SECOND_EMAIL, NOA_PASSWORD, NOA_BIRTH_DATE)


@pytest.fixture
def noa_data(client: TestClient, clock: FakeClock, classifier: FakeClassifier) -> dict[str, Any]:
    """Noa, signed in, with data in every table. See helpers.seed_noa for what that is."""
    return seed_noa(client, clock, classifier)
