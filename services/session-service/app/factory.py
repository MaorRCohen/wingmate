"""Builds the session-service app from an engine, settings and a clock.

main.py wires in the real settings and clock. Tests pass a test database and a fake clock.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.engine import Engine

from app.clock import Clock
from app.db import create_schema
from app.insight_client import InsightClient
from app.routes import router
from app.settings import Settings
from wingmate_common import create_app

SERVICE_NAME = "session-service"


def create_session_app(
    engine: Engine, settings: Settings, clock: Clock, insight: InsightClient
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        create_schema(engine)
        yield

    app = create_app(SERVICE_NAME, lifespan=lifespan)
    app.state.engine = engine
    app.state.settings = settings
    app.state.clock = clock
    app.state.insight = insight
    app.include_router(router)
    return app
