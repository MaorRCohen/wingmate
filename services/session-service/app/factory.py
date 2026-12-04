"""Builds the session-service app from an engine, settings and a clock.

main.py wires in the real settings and clock. Tests pass a test database and a fake clock.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from sqlalchemy.engine import Engine

from app.agent.checkpoint import postgres_checkpointer
from app.agent.graph import build_chat_graph
from app.agent.memory_store import postgres_memory_store
from app.clock import Clock
from app.db import create_schema
from app.insight_client import InsightClient
from app.internal_api import router as internal_router
from app.knowledge_client import KnowledgeClient
from app.memories import MemoryService
from app.routes import router
from app.safety.classifier import Classifier
from app.settings import Settings
from app.tracing import Tracing
from wingmate_common import create_app

SERVICE_NAME = "session-service"


def create_session_app(
    engine: Engine,
    settings: Settings,
    clock: Clock,
    insight: InsightClient,
    knowledge: KnowledgeClient,
    llm: BaseChatModel,
    classifier: Classifier,
    embeddings: Embeddings,
    tracing: Tracing | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        create_schema(engine)
        with (
            postgres_checkpointer(engine) as checkpointer,
            postgres_memory_store(engine, embeddings, settings.embed_model_id) as store,
        ):
            memories = MemoryService(store, clock, settings)
            app.state.memories = memories
            app.state.checkpointer = checkpointer
            app.state.graph = build_chat_graph(
                llm=llm,
                classifier=classifier,
                knowledge=knowledge,
                memories=memories,
                checkpointer=checkpointer,
                clock=clock,
                settings=settings,
            )
            yield

    app = create_app(SERVICE_NAME, lifespan=lifespan)
    app.state.engine = engine
    app.state.settings = settings
    app.state.clock = clock
    app.state.insight = insight
    app.state.knowledge = knowledge
    app.state.tracing = tracing or Tracing()  # no client: tracing off
    app.state.sleep = sleep  # the account delete's second sweep waits with this
    app.include_router(router)
    app.include_router(internal_router)
    return app
