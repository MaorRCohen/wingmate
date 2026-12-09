"""Shared test fixtures.

Tests run against a real Postgres given by TEST_DATABASE_URL (CI starts one as a service
container). Session-service, Bedrock and Langfuse are always fakes: no test uses the network.

WARNING: each test drops the `insight` schema of the database at TEST_DATABASE_URL.
Only point it at a throwaway database.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from app.db import SCHEMA, make_engine
from app.factory import create_insight_app
from app.migrate import migrate
from app.summaries import SummaryService
from app.weeks import WeekService
from app.mailer import MemoryMailer
from app.progress_email import ProgressEmails
from fakes import (
    FakeProgressTracer,
    FakeSessionClient,
    FakeSummaryModel,
    FakeTextModel,
    FakeTracer,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helpers import NOW, TEST_INTERNAL_TOKEN
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session


@pytest.fixture
def database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.fail("TEST_DATABASE_URL is not set. Point it at a throwaway Postgres.")
    return url


@pytest.fixture
def engine(database_url: str) -> Iterator[Engine]:
    engine = make_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
    migrate(engine)  # the schema comes from the migrations, as it does on the server
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def internal_token(monkeypatch: pytest.MonkeyPatch) -> str:
    # Every test runs with the internal token set, as in the real stack.
    monkeypatch.setenv("INTERNAL_TOKEN", TEST_INTERNAL_TOKEN)
    return TEST_INTERNAL_TOKEN


@pytest.fixture
def sessions() -> FakeSessionClient:
    return FakeSessionClient()


@pytest.fixture
def model() -> FakeSummaryModel:
    return FakeSummaryModel()


@pytest.fixture
def tracer() -> FakeTracer:
    return FakeTracer()


@pytest.fixture
def summaries(
    engine: Engine, sessions: FakeSessionClient, model: FakeSummaryModel, tracer: FakeTracer
) -> SummaryService:
    return SummaryService(
        engine=engine,
        sessions=sessions,
        model=model,
        tracer=tracer,
        clock=lambda: NOW,
    )


@pytest.fixture
def weeks(engine: Engine, sessions: FakeSessionClient, summaries: SummaryService) -> WeekService:
    return WeekService(engine=engine, sessions=sessions, summaries=summaries, clock=lambda: NOW)


@pytest.fixture
def text_model() -> FakeTextModel:
    return FakeTextModel()


@pytest.fixture
def mailer() -> MemoryMailer:
    return MemoryMailer()


@pytest.fixture
def progress(
    engine: Engine,
    sessions: FakeSessionClient,
    mailer: MemoryMailer,
    text_model: FakeTextModel,
) -> ProgressEmails:
    return ProgressEmails(
        engine=engine,
        sessions=sessions,
        mailer=mailer,
        model=text_model,
        tracer=FakeProgressTracer(),
        clock=lambda: NOW,
    )


@pytest.fixture
def app(
    engine: Engine,
    summaries: SummaryService,
    weeks: WeekService,
    progress: ProgressEmails,
) -> FastAPI:
    return create_insight_app(engine, summaries=summaries, weeks=weeks, progress=progress)


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    # Sends the internal token with every request, as the other services do.
    return TestClient(app, headers={"X-Internal-Token": TEST_INTERNAL_TOKEN})


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session
