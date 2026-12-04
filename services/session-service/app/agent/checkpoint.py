"""The LangGraph checkpointer: conversation state in Postgres, in the session schema.

The checkpointer uses the same database as the app's engine, so tests and production always match.
Its tables are created inside the session schema through the connection's search_path.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy.engine import Engine

from app.db import SCHEMA


def libpq_url(engine: Engine) -> str:
    """The engine's database as a libpq URL: same server, database and user, without the driver."""
    return engine.url.set(drivername="postgresql").render_as_string(hide_password=False)


@contextmanager
def postgres_checkpointer(engine: Engine) -> Iterator[PostgresSaver]:
    """Opens a small pool, creates the checkpoint tables if needed, and closes the pool on exit."""
    pool = ConnectionPool(
        libpq_url(engine),
        min_size=1,
        max_size=5,
        open=False,
        kwargs={
            "autocommit": True,  # PostgresSaver expects autocommit connections
            "prepare_threshold": 0,
            "row_factory": dict_row,
            "options": f"-c search_path={SCHEMA}",
        },
    )
    pool.open(wait=True)
    try:
        saver = PostgresSaver(pool)
        saver.setup()
        yield saver
    finally:
        pool.close()
