"""The migrate script: brings the session schema to the latest revision. Safe on every deploy.

Run as `python -m app.migrate` (the session-migrate service in docker-compose.yml). It exits 0 when
the schema is at head, 1 when a migration fails. The rules are in
wingmate_common.migrations.migrate_schema. For this schema (LangGraph's tables do not count):
- No app tables yet: `upgrade head` creates everything.
- Exactly main's five tables and no version table (the EC2 server today): stamp 001_baseline,
  which records that the schema is already the baseline, then `upgrade head` runs.
- Has a version table: `upgrade head`, which does nothing when there is nothing new.
- Anything else: stop. Guessing would risk the data.
"""

from __future__ import annotations

import sys
from pathlib import Path

from alembic.config import Config
from sqlalchemy.engine import Engine

from app.db import LANGGRAPH_TABLES, SCHEMA, database_url_from_env
from wingmate_common.migrations import migrate_schema, run_migrate_cli

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"
BASELINE = "001_baseline"
# main's create_all makes these five. Together, with no version table, they are the baseline.
MAIN_TABLES = frozenset({"user", "week", "part", "risk_alert", "citation"})


def migrate(engine: Engine, config: Config | None = None) -> None:
    """Bring the session schema to head. Raises if a migration fails or the state is unknown."""
    migrate_schema(
        engine,
        alembic_ini=ALEMBIC_INI,
        schema=SCHEMA,
        baseline=BASELINE,
        main_tables=MAIN_TABLES,
        ignored_tables=LANGGRAPH_TABLES,
        config=config,
    )


def main() -> int:
    return run_migrate_cli(
        migrate,
        database_url=database_url_from_env,
        done="Session schema is at the latest migration.",
    )


if __name__ == "__main__":
    sys.exit(main())
