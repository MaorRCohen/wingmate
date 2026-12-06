"""The migration lock every service's migrate script takes.

A Postgres advisory lock held for the whole run, on its own connection. Two migrate runs against
the same database can never overlap: the second waits until the first is done. One key serves all
services: their runs are one-shot and rare, so serializing them costs nothing. Never change it.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text
from sqlalchemy.engine import Engine

# Fixed for every service: a changed key would not exclude a run that uses the old one.
MIGRATION_LOCK_KEY = 7364821503


@contextmanager
def migration_lock(engine: Engine) -> Iterator[None]:
    """Holds the migration lock until the block ends. Waits while another run holds it.

    The lock is a session lock on its own connection, so the migrations, which use other
    connections, run while it is held.
    """
    connection = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
    try:
        connection.execute(text("SELECT pg_advisory_lock(:key)"), {"key": MIGRATION_LOCK_KEY})
        yield
    finally:
        # A pooled connection keeps its session, so the lock is released explicitly. A connection
        # that cannot unlock is dropped instead of going back to the pool with the lock still held.
        try:
            connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": MIGRATION_LOCK_KEY})
        except Exception:
            connection.invalidate()
            raise
        finally:
            connection.close()
