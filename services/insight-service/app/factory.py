"""Builds the insight-service app from an engine and the summary service.

main.py wires in the real settings and clients. Tests pass a test database and fakes. The schema is
not created here: the migrations are the only source of it (app/migrate.py), and insight-migrate
runs them before this service starts.

The heartbeat is a background thread, started with the app and stopped with it. With an interval
of 0 (the tests) there is no thread.
"""

from __future__ import annotations

import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.engine import Engine
from wingmate_common import create_app

from app.heartbeat import Heartbeat, run_heartbeat
from app.internal_api import router as internal_router
from app.progress_email import ProgressEmails
from app.summaries import SummaryService
from app.weeks import WeekService

SERVICE_NAME = "insight-service"
STOP_WAIT_S = 5.0


def create_insight_app(
    engine: Engine,
    *,
    summaries: SummaryService,
    weeks: WeekService,
    progress: ProgressEmails,
    heartbeat: Heartbeat | None = None,
    heartbeat_interval_s: float = 0.0,
) -> FastAPI:
    stop = threading.Event()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        thread: threading.Thread | None = None
        if heartbeat is not None and heartbeat_interval_s > 0:
            thread = threading.Thread(
                target=run_heartbeat,
                args=(heartbeat, stop, heartbeat_interval_s),
                name="heartbeat",
                daemon=True,
            )
            thread.start()
        app.state.heartbeat_thread = thread
        try:
            yield
        finally:
            stop.set()
            if thread is not None:
                thread.join(timeout=STOP_WAIT_S)

    app = create_app(SERVICE_NAME, lifespan=lifespan)
    app.state.engine = engine
    app.state.summaries = summaries
    app.state.weeks = weeks
    app.state.progress = progress
    app.state.heartbeat_thread = None
    app.include_router(internal_router)
    return app
