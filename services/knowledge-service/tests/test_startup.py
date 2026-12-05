from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db import Question, ResearchDoc
from app.factory import create_knowledge_app
from helpers import INTERNAL_HEADERS

TABLES = {"question", "answer", "research_doc", "answer_finding"}


def test_startup_creates_the_knowledge_tables(client: TestClient, engine: Engine):
    tables = set(inspect(engine).get_table_names(schema="knowledge"))

    assert TABLES <= tables


def test_startup_seeds_15_questions_and_the_29_library_cards(client: TestClient, db: Session):
    assert db.scalar(select(func.count()).select_from(Question)) == 15
    assert db.scalar(select(func.count()).select_from(ResearchDoc)) == 29
    assert db.scalar(
        select(func.count()).select_from(ResearchDoc).where(ResearchDoc.card_id.is_(None))
    ) == 0


class UnavailableEmbedder:
    def embed(self, text: str) -> list[float]:
        raise RuntimeError("bedrock unavailable (synthetic outage)")


def test_startup_survives_an_embedding_outage_and_seeds_research_on_next_start(
    engine: Engine, embedder, db: Session
):
    outage_app = create_knowledge_app(engine=engine, embedder=UnavailableEmbedder())
    with TestClient(outage_app, headers=INTERNAL_HEADERS) as client:
        assert client.get("/health").status_code == 200
        assert len(client.get("/questions").json()) == 15
    assert db.scalar(select(func.count()).select_from(ResearchDoc)) == 0

    with TestClient(create_knowledge_app(engine=engine, embedder=embedder)):
        pass

    assert db.scalar(select(func.count()).select_from(ResearchDoc)) == 29


def test_restarting_does_not_duplicate_seed_data(app, db: Session):
    with TestClient(app):
        pass
    with TestClient(app):
        pass

    assert db.scalar(select(func.count()).select_from(Question)) == 15
    assert db.scalar(select(func.count()).select_from(ResearchDoc)) == 29
