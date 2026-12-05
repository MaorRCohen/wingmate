"""Builds the knowledge-service app from an engine and an embedding client.

main.py wires in the real settings. Tests pass a test database and a fake embedder.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.embeddings import EmbeddingClient
from app.research_library import load_cards
from app.routes import router
from app.seed import seed_questions, seed_research_library
from wingmate_common import create_app

SERVICE_NAME = "knowledge-service"


def create_knowledge_app(engine: Engine, embedder: EmbeddingClient) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        # The schema is not created here: the migrations are the only source of it (app/migrate.py),
        # and the knowledge-migrate service runs them before this service starts.
        # An invalid cards file raises here, so the service does not start with a bad library.
        cards = load_cards()
        with Session(engine) as session:
            seed_questions(session)
            seed_research_library(session, embedder, cards)
        yield

    app = create_app(SERVICE_NAME, lifespan=lifespan)
    app.state.engine = engine
    app.state.embedder = embedder
    app.include_router(router)
    return app
