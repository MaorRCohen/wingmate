"""A read-only description of the session schema, and the comparison the drift check runs on it.

The description lists the tables, columns (type and nullability) and indexes of the session schema.
LangGraph's tables and the version table are left out. The baseline is
migrations/baseline_schema.json: what 001_baseline creates. The test suite checks that the file is
exactly that, since 001 is frozen.

Only the columns that the revisions after the baseline add (EXPECTED_BY_002: 002 and every later
revision, one entry per column) are expected differences from the baseline. Anything else is drift.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.db import LANGGRAPH_TABLES, SCHEMA

SNAPSHOT_PATH = Path(__file__).resolve().parent.parent / "migrations" / "baseline_schema.json"
VERSION_TABLE = "alembic_version"
IGNORED_TABLES = LANGGRAPH_TABLES | {VERSION_TABLE}

# What 002 and the revisions after it add to the baseline. These, and only these, may differ from
# the baseline without drift. Each later schema revision lists its new columns here.
EXPECTED_BY_002: dict[str, dict[str, dict[str, Any]]] = {
    "user": {
        "is_premium": {"type": "boolean", "nullable": False},
        "reminder_consent": {"type": "boolean", "nullable": False},
        "address_form": {"type": "character varying(1)", "nullable": False},
        "theme": {"type": "character varying(16)", "nullable": False},
        "avatar": {"type": "character varying(16)", "nullable": False},
        "display_name": {"type": "character varying(40)", "nullable": True},
        "onboarding_done": {"type": "boolean", "nullable": False},
        "progress_email_consent_at": {"type": "timestamp with time zone", "nullable": True},
    },
    "week": {"time_notice_shown": {"type": "boolean", "nullable": False}},
}


@dataclass(frozen=True)
class Difference:
    text: str
    covered: bool  # True when 002 is expected to make this difference


@contextmanager
def read_only_transaction(engine: Engine) -> Iterator[Connection]:
    """A transaction that cannot write. SET TRANSACTION is the first statement, so it applies to
    this transaction only, and a pooled connection keeps no read-only setting afterwards."""
    with engine.connect() as connection, connection.begin():
        connection.execute(text("SET TRANSACTION READ ONLY"))
        yield connection


def describe(connection: Connection) -> dict[str, Any]:
    """The session schema: {"tables": {name: {"columns": {...}, "indexes": {...}}}}. Reads only."""
    tables: dict[str, dict[str, Any]] = {}

    def table(name: str) -> dict[str, Any]:
        return tables.setdefault(name, {"columns": {}, "indexes": {}})

    columns = connection.execute(
        text(
            """
            SELECT c.relname AS table_name, a.attname AS column_name,
                   format_type(a.atttypid, a.atttypmod) AS column_type,
                   NOT a.attnotnull AS nullable
            FROM pg_attribute a
            JOIN pg_class c ON c.oid = a.attrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = :schema AND c.relkind = 'r' AND a.attnum > 0 AND NOT a.attisdropped
            ORDER BY c.relname, a.attnum
            """
        ),
        {"schema": SCHEMA},
    ).all()
    for row in columns:
        if row.table_name not in IGNORED_TABLES:
            table(row.table_name)["columns"][row.column_name] = {
                "type": row.column_type,
                "nullable": row.nullable,
            }

    indexes = connection.execute(
        text(
            "SELECT tablename, indexname, indexdef FROM pg_indexes "
            "WHERE schemaname = :schema ORDER BY tablename, indexname"
        ),
        {"schema": SCHEMA},
    ).all()
    for row in indexes:
        if row.tablename not in IGNORED_TABLES:
            table(row.tablename)["indexes"][row.indexname] = row.indexdef
    return {"tables": tables}


def recorded_revision(connection: Connection) -> str | None:
    """The revision Alembic recorded, or None when there is no version table. Reads only."""
    qualified = f"{SCHEMA}.{VERSION_TABLE}"
    exists = connection.execute(
        text("SELECT to_regclass(:name) IS NOT NULL"), {"name": qualified}
    ).scalar()
    if not exists:
        return None
    return connection.execute(
        text(f"SELECT string_agg(version_num, ',') FROM {qualified}")
    ).scalar()


def compare(baseline: dict[str, Any], live: dict[str, Any]) -> list[Difference]:
    """Every difference between the live schema and the baseline, each marked covered or not."""
    found: list[Difference] = []
    base_tables, live_tables = baseline["tables"], live["tables"]
    for name in sorted(set(base_tables) | set(live_tables)):
        if name not in live_tables:
            found.append(Difference(f"missing table {name}", covered=False))
            continue
        if name not in base_tables:
            found.append(Difference(f"extra table {name}", covered=False))
            continue
        base, now = base_tables[name], live_tables[name]
        for column in sorted(set(base["columns"]) | set(now["columns"])):
            was, is_now = base["columns"].get(column), now["columns"].get(column)
            if was is None:
                expected = EXPECTED_BY_002.get(name, {}).get(column)
                found.append(
                    Difference(
                        f"extra column {name}.{column} ({is_now['type']})",
                        covered=is_now == expected,
                    )
                )
            elif is_now is None:
                found.append(Difference(f"missing column {name}.{column}", covered=False))
            elif was != is_now:
                found.append(
                    Difference(
                        f"column {name}.{column} changed: baseline {was}, live {is_now}",
                        covered=False,
                    )
                )
        for index in sorted(set(base["indexes"]) | set(now["indexes"])):
            was, is_now = base["indexes"].get(index), now["indexes"].get(index)
            if was is None:
                found.append(Difference(f"extra index {index} on {name}", covered=False))
            elif is_now is None:
                found.append(Difference(f"missing index {index} on {name}", covered=False))
            elif was != is_now:
                found.append(Difference(f"index {index} on {name} changed", covered=False))
    return found
