"""Shared test fixtures.

Tests run against a real Postgres given by TEST_DATABASE_URL (CI starts one as a service
container). The clock is always fake and nothing calls the network or Bedrock.

WARNING: each test drops the `session` schema of the database at TEST_DATABASE_URL.
Only point it at a throwaway database.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db import SCHEMA, make_engine
from app.factory import create_session_app
from app.settings import Settings
from helpers import NOW, TEST_JWT_SECRET, FakeClock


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
    yield engine
    engine.dispose()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(NOW)


@pytest.fixture
def settings() -> Settings:
    return Settings(jwt_secret=TEST_JWT_SECRET, cookie_secure=False)


@pytest.fixture
def app(engine: Engine, settings: Settings, clock: FakeClock) -> FastAPI:
    return create_session_app(engine=engine, settings=settings, clock=clock)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    # Entering the client runs the startup hook, which creates the schema and tables.
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session
