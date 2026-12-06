"""The migrate script: brings the session schema to the latest revision. Safe on every deploy.

Run as `python -m app.migrate` (the session-migrate service in docker-compose.yml). It exits 0 when
the schema is at head, 1 when a migration fails. A failed migration is rolled back; the ones before
it stay applied. The whole run holds the migration lock, so two runs never overlap.

What it does, by the state of the session schema (LangGraph's tables do not count):
- No app tables yet: `upgrade head` creates everything.
- Exactly main's five tables and no version table (the EC2 server today): stamp 001_baseline,
  which records that the schema is already the baseline, then `upgrade head` runs.
- Has a version table: `upgrade head`, which does nothing when there is nothing new.
- Anything else: stop. Guessing would risk the data.
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.engine import Engine

from app.db import LANGGRAPH_TABLES, SCHEMA, database_url_from_env, make_engine
from wingmate_common.migrations import migration_lock

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"
BASELINE = "001_baseline"
VERSION_TABLE = "alembic_version"
# main's create_all makes these five. Together, with no version table, they are the baseline.
MAIN_TABLES = frozenset({"user", "week", "part", "risk_alert", "citation"})


class UnknownSchemaState(Exception):
    """The session schema has tables that are neither a fresh schema nor main's schema."""


def alembic_config() -> Config:
    return Config(str(ALEMBIC_INI))


def migrate(engine: Engine, config: Config | None = None) -> None:
    """Bring the session schema to head. Raises if a migration fails or the state is unknown."""
    with migration_lock(engine):
        config = config or alembic_config()
        config.attributes["engine"] = engine
        names = set(inspect(engine).get_table_names(schema=SCHEMA))
        if VERSION_TABLE not in names:
            tables = names - LANGGRAPH_TABLES
            if tables == MAIN_TABLES:
                command.stamp(config, BASELINE)
            elif tables:
                raise UnknownSchemaState(
                    f"The {SCHEMA} schema has tables that are neither a fresh schema nor main's "
                    f"five tables: {sorted(tables)}. Not migrating: fix the schema by hand first."
                )
        command.upgrade(config, "head")


def main() -> int:
    engine = make_engine(database_url_from_env())
    try:
        migrate(engine)
    except Exception:
        # The traceback shows the failing migration. Nothing here prints the database URL.
        traceback.print_exc()
        print("Migration failed. The failing migration was rolled back.", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print("Session schema is at the latest migration.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
