"""Builds the knowledge-service app from an engine and an embedding client.

main.py wires in the real settings. Tests pass a test database and a fake embedder.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db import create_schema
from app.embeddings import EmbeddingClient
from app.routes import router
from app.seed import seed_placeholder_data
from wingmate_common import create_app

SERVICE_NAME = "knowledge-service"


def create_knowledge_app(engine: Engine, embedder: EmbeddingClient) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        create_schema(engine)
        with Session(engine) as session:
            seed_placeholder_data(session, embedder)
        yield

    app = create_app(SERVICE_NAME, lifespan=lifespan)
    app.state.engine = engine
    app.state.embedder = embedder
    app.include_router(router)
    return app
