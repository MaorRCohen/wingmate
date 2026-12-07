"""Shared test fixtures.

Tests run against a real Postgres with pgvector, given by TEST_DATABASE_URL (CI starts one as a
service container). Bedrock is never called: every test uses FakeEmbeddingClient.

WARNING: each test drops the `knowledge` schema of the database at TEST_DATABASE_URL.
Only point it at a throwaway database.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
from collections.abc import Callable, Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db import SCHEMA, ResearchDoc, make_engine
from app.embeddings import EMBEDDING_DIM
from app.factory import create_knowledge_app
from app.migrate import migrate
from helpers import INTERNAL_HEADERS, TEST_INTERNAL_TOKEN


class FakeEmbeddingClient:
    """Deterministic stand-in for Bedrock.

    Words are hashed into EMBEDDING_DIM buckets, so texts that share words are similar.
    """

    model_id = "fake-embedding-model"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)

    def _vector(self, text: str) -> list[float]:
        self.calls.append(text)
        vector = [0.0] * EMBEDDING_DIM
        for word in re.findall(r"[a-z]+", text.lower()) or ["<empty>"]:
            digest = hashlib.sha256(word.encode()).digest()
            vector[int.from_bytes(digest[:4], "big") % EMBEDDING_DIM] += 1.0
        norm = math.sqrt(sum(value * value for value in vector))
        return [value / norm for value in vector]


@pytest.fixture
def database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.fail("TEST_DATABASE_URL is not set. Point it at a Postgres with pgvector.")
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
def embedder() -> FakeEmbeddingClient:
    return FakeEmbeddingClient()


@pytest.fixture
def app(engine: Engine, embedder: FakeEmbeddingClient) -> FastAPI:
    return create_knowledge_app(engine=engine, embedder=embedder)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    # Sends the internal token with every request, as session-service does.
    # Entering the client runs the startup hook: load the research library. The questions come
    # from the migrations (the engine fixture above).
    with TestClient(app, headers=INTERNAL_HEADERS) as test_client:
        yield test_client


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


@pytest.fixture
def add_research_doc(db: Session, embedder: FakeEmbeddingClient) -> Callable[..., int]:
    """Adds a synthetic card of its own. It has no DOI source, so it exists only in tests."""
    card_ids = iter(range(1000, 10_000))

    def _add(*, title: str, chunk_text: str) -> int:
        doc = ResearchDoc(
            card_id=next(card_ids),
            kind="research",
            sources=[],
            read=None,
            license=None,
            finding=chunk_text,
            agent_can_offer="Synthetic offer.",
            tags=["synthetic"],
            evidence="Synthetic evidence note",
            types=["understanding"],
            mention_to_user=None,
            title=title,
            publisher="synthetic test source",
            url=None,
            evidence_level="medium",
            study_design="rct",
            sample_size=None,
            n_studies=None,
            topic="synthetic",
            chunk_text=chunk_text,
            embedding=embedder.embed_documents([chunk_text])[0],
            embed_model=embedder.model_id,
        )
        db.add(doc)
        db.commit()
        return doc.id

    return _add
