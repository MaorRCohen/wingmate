"""Builds the session-service app from an engine, settings and a clock.

main.py wires in the real settings and clock. Tests pass a test database and a fake clock.
"""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator, Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.engine import Engine

from app.agent.checkpoint import postgres_checkpointer
from app.agent.graph import build_chat_graph
from app.agent.memory_store import postgres_memory_store
from app.chat import GRAPH_WORKERS
from app.clock import Clock
from app.guardrail import Guardrail
from app.insight_client import InsightClient
from app.internal_api import router as internal_router
from app.knowledge_client import KnowledgeClient
from app.memories import MemoryService
from app.routes import router
from app.safety.classifier import Classifier
from app.settings import Settings
from app.tracing import Tracing
from app.web import mount_web
from wingmate_common import create_app

SERVICE_NAME = "session-service"
logger = logging.getLogger(__name__)


def check_time_limits(settings: Settings) -> None:
    """Refuses to start unless every chat ends before the account delete's second sweep runs.

    A chat still running at the sweep could write after it. The chat deadline is the longest a
    chat can run, so it must stay below the sweep's delay.
    """
    if settings.chat_deadline_s >= settings.delete_sweep_delay_s:
        reason = (
            f"CHAT_DEADLINE_S ({settings.chat_deadline_s}) must be below DELETE_SWEEP_DELAY_S "
            f"({settings.delete_sweep_delay_s}): a chat still running when the second sweep "
            "runs could write after it"
        )
        logger.error("refusing to start: %s", reason)
        raise RuntimeError(reason)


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
    guardrail: Guardrail | None = None,  # None: the Bedrock Guardrail is off
) -> FastAPI:
    check_time_limits(settings)
    graph_pool = ThreadPoolExecutor(max_workers=GRAPH_WORKERS, thread_name_prefix="chat-graph")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        with (
            postgres_checkpointer(engine) as checkpointer,
            postgres_memory_store(engine, embeddings, settings.embed_model_id) as store,
        ):
            memories = MemoryService(store, clock, settings)
            app.state.memories = memories
            app.state.checkpointer = checkpointer

            def build_graph(saver: BaseCheckpointSaver) -> CompiledStateGraph:
                # Each chat run gets its own graph, around a deferred saver.
                return build_chat_graph(
                    llm=llm,
                    classifier=classifier,
                    knowledge=knowledge,
                    memories=memories,
                    checkpointer=saver,
                    clock=clock,
                    settings=settings,
                    guardrail=guardrail,
                )

            app.state.build_graph = build_graph
            app.state.graph = build_graph(checkpointer)
            try:
                yield
            finally:
                graph_pool.shutdown(wait=False, cancel_futures=True)

    app = create_app(SERVICE_NAME, lifespan=lifespan)
    app.state.graph_pool = graph_pool
    app.state.engine = engine
    app.state.settings = settings
    app.state.clock = clock
    app.state.insight = insight
    app.state.knowledge = knowledge
    app.state.tracing = tracing or Tracing()  # no client: tracing off
    app.state.sleep = sleep  # the account delete's second sweep waits with this
    app.include_router(router)
    app.include_router(internal_router)
    # The web UI, when its build is there. After every API router, so an API route always wins.
    mount_web(app, Path(settings.web_dist_dir))
    return app
