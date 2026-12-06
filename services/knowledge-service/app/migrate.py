"""The migrate script: brings the knowledge schema to the latest revision. Safe on every deploy.

Run as `python -m app.migrate` (the knowledge-migrate service in docker-compose.yml). It exits
0 when the schema is at head, 1 when a migration fails. A failed migration is rolled back.

What it does, by the state of the knowledge schema:
- Missing or empty: `upgrade head` creates everything.
- The tables main creates with create_all and no version table (the EC2 server today): stamp
  001_baseline, which records that the schema is already the baseline, then `upgrade head` runs.
- Has a version table: `upgrade head`, which does nothing when there is nothing new.
- Some main tables but not all, or other tables: stop. Guessing would risk the data.
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.engine import Engine

from app.db import SCHEMA, database_url_from_env, make_engine
from wingmate_common.migrations import migration_lock

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"
BASELINE = "001_baseline"
VERSION_TABLE = "alembic_version"
# The tables main's create_all makes. Together, with no version table, they are the baseline.
MAIN_TABLES = frozenset({"question", "answer", "research_doc", "answer_finding"})


class UnknownSchemaState(Exception):
    """The knowledge schema has tables that are neither a fresh schema nor main's schema."""


def migrate(engine: Engine) -> None:
    """Bring the knowledge schema to head. Raises if a migration fails or the state is unknown.

    The whole run holds the migration lock, so two runs never overlap (see wingmate_common).
    """
    with migration_lock(engine):
        tables = set(inspect(engine).get_table_names(schema=SCHEMA))
        config = Config(str(ALEMBIC_INI))
        config.attributes["engine"] = engine

        if VERSION_TABLE not in tables and tables:
            if not MAIN_TABLES <= tables:
                raise UnknownSchemaState(
                    f"The {SCHEMA} schema has tables without a version table, and not all of"
                    f" main's tables: {sorted(tables)}. Not migrating: fix it by hand first."
                )
            command.stamp(config, BASELINE)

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
    print("Knowledge schema is at the latest migration.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
