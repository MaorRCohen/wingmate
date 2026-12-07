"""Builds the insight-service app from an engine.

main.py wires in the real database. Tests pass a test database. The schema is not created here:
the migrations are the only source of it (app/migrate.py), and insight-migrate runs them before
this service starts.
"""

from __future__ import annotations

from fastapi import FastAPI
from sqlalchemy.engine import Engine

from app.internal_api import router as internal_router
from wingmate_common import create_app

SERVICE_NAME = "insight-service"


def create_insight_app(engine: Engine) -> FastAPI:
    app = create_app(SERVICE_NAME)
    app.state.engine = engine
    app.include_router(internal_router)
    return app
