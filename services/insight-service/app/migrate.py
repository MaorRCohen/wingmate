"""The migrate script: brings the insight schema to the latest revision. Safe on every deploy.

Run as `python -m app.migrate` (the insight-migrate service in docker-compose.yml). It exits 0 when
the schema is at head, 1 when a migration fails. The rules are in
wingmate_common.migrations.migrate_schema. This service has no schema from before its migrations,
so an empty schema is created by `upgrade head`, and anything else with no version table is refused.
"""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy.engine import Engine

from app.db import SCHEMA, database_url_from_env
from wingmate_common.migrations import migrate_schema, run_migrate_cli

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


def migrate(engine: Engine) -> None:
    """Bring the insight schema to head. Raises if a migration fails or the state is unknown."""
    migrate_schema(engine, alembic_ini=ALEMBIC_INI, schema=SCHEMA)


def main() -> int:
    return run_migrate_cli(
        migrate,
        database_url=database_url_from_env,
        done="Insight schema is at the latest migration.",
    )


if __name__ == "__main__":
    sys.exit(main())
