import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.db import SCHEMA, Question, ResearchDoc
from app.factory import create_knowledge_app
from helpers import INTERNAL_HEADERS


def test_startup_never_creates_the_schema(app, engine: Engine):
    # The migrations create the schema (app/migrate.py). Startup only seeds, so on a database that
    # has not been migrated it fails rather than creating tables.
    with engine.begin() as connection:
        connection.execute(text(f"DROP SCHEMA {SCHEMA} CASCADE"))

    with pytest.raises(ProgrammingError), TestClient(app, headers=INTERNAL_HEADERS):
        pass

    assert inspect(engine).get_table_names(schema=SCHEMA) == []


def test_startup_seeds_the_29_library_cards_and_leaves_the_99_questions_alone(
    client: TestClient, db: Session
):
    # The questions come from migration 004. Startup does not write to the question table.
    assert db.scalar(select(func.count()).select_from(Question)) == 99
    assert db.scalar(select(func.count()).select_from(ResearchDoc)) == 29
    assert (
        db.scalar(
            select(func.count()).select_from(ResearchDoc).where(ResearchDoc.card_id.is_(None))
        )
        == 0
    )


class UnavailableEmbedder:
    model_id = "fake-embedding-model"

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        raise RuntimeError("bedrock unavailable (synthetic outage)")

    def embed_query(self, text: str) -> list[float]:
        raise RuntimeError("bedrock unavailable (synthetic outage)")


def test_startup_survives_an_embedding_outage_and_seeds_research_on_next_start(
    engine: Engine, embedder, db: Session
):
    outage_app = create_knowledge_app(engine=engine, embedder=UnavailableEmbedder())
    with TestClient(outage_app, headers=INTERNAL_HEADERS) as client:
        assert client.get("/health").status_code == 200
        assert len(client.get("/questions").json()) == 99
    assert db.scalar(select(func.count()).select_from(ResearchDoc)) == 0

    with TestClient(create_knowledge_app(engine=engine, embedder=embedder)):
        pass

    assert db.scalar(select(func.count()).select_from(ResearchDoc)) == 29


def test_restarting_does_not_duplicate_or_restore_questions(app, db: Session):
    with TestClient(app):
        pass
    with TestClient(app):
        pass

    assert db.scalar(select(func.count()).select_from(Question)) == 99
    assert db.scalar(select(func.count()).select_from(ResearchDoc)) == 29
