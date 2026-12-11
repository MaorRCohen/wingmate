"""Migration code shared by the services: the advisory lock, the Alembic environment, the migrate
run, the script's entry point, and the two checks the tests use.

A service supplies only what is its own: its schema, its models, its baseline revision, the tables
that are main's, and the tables that are not its own (LangGraph's, in session-service). Its env.py
and migrate.py call these functions; nothing here knows a service's tables.
"""

from __future__ import annotations

import sys
import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from logging.config import fileConfig
from pathlib import Path
from typing import Any

from alembic import command, context
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import MetaData, inspect, text
from sqlalchemy.engine import Engine, create_engine

# One key for every service: a changed key would not exclude a run that uses the old one.
MIGRATION_LOCK_KEY = 7364821503
VERSION_TABLE = "alembic_version"


class UnknownSchemaState(Exception):
    """The schema has tables that are neither a fresh schema nor main's baseline, and no version."""


def make_engine(database_url: str) -> Engine:
    # hide_parameters: a failed statement's error never shows its parameters, which can hold user
    # text. The logs and the error responses then carry the SQL only.
    return create_engine(database_url, pool_pre_ping=True, hide_parameters=True)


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
            unlock = text("SELECT pg_advisory_unlock(:key)")
            connection.execute(unlock, {"key": MIGRATION_LOCK_KEY})
        except Exception:
            connection.invalidate()
            raise
        finally:
            connection.close()


def alembic_config(
    alembic_ini: Path, engine: Engine | None = None, script_location: str | None = None
) -> Config:
    config = Config(str(alembic_ini))
    if script_location is not None:
        config.set_main_option("script_location", script_location)
    if engine is not None:
        config.attributes["engine"] = engine
    return config


def autogenerate_filter(
    schema: str, ignored_tables: frozenset[str] = frozenset()
) -> Callable[[str | None, str, dict[str, Any]], bool]:
    """The include filter for autogenerate: this schema only, and not the ignored tables."""

    def include(name: str | None, type_: str, parent_names: dict[str, Any]) -> bool:
        if type_ == "schema":
            return name == schema  # Alembic passes None for the default schema, which is not ours
        if type_ == "table":
            return name not in ignored_tables
        return True

    return include


def run_alembic_env(
    *,
    schema: str,
    target_metadata: MetaData,
    include_name: Callable[[str | None, str, dict[str, Any]], bool],
    database_url: Callable[[], str],
) -> None:
    """The whole of a service's migrations/env.py.

    The engine comes from config.attributes when migrate() passes one, so the migrate script and the
    tests use this same code path as the CLI. The CLI reads the URL from database_url().
    """
    config = context.config
    if config.config_file_name is not None and config.attributes.get("engine") is None:
        fileConfig(config.config_file_name)  # the CLI only: the migrate script logs itself
    if context.is_offline_mode():
        raise RuntimeError(
            "Offline (SQL script) mode is not supported. Migrate the live database."
        )
    engine: Engine | None = config.attributes.get("engine")
    if engine is not None:
        _run_migrations(engine, schema, target_metadata, include_name)
        return
    engine = make_engine(database_url())
    try:
        _run_migrations(engine, schema, target_metadata, include_name)
    finally:
        engine.dispose()


def _run_migrations(
    engine: Engine,
    schema: str,
    target_metadata: MetaData,
    include_name: Callable[[str | None, str, dict[str, Any]], bool],
) -> None:
    # The schema must exist before Alembic creates the version table in it.
    with engine.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema}"))
    # Each migration runs in its own transaction: a failing one is rolled back, and the ones
    # before it stay applied.
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            version_table_schema=schema,
            include_schemas=True,
            include_name=include_name,
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()


def migrate_schema(
    engine: Engine,
    *,
    alembic_ini: Path,
    schema: str,
    baseline: str | None = None,
    main_tables: frozenset[str] = frozenset(),
    ignored_tables: frozenset[str] = frozenset(),
    config: Config | None = None,
) -> None:
    """Brings the schema to head. The whole run holds the migration lock.

    - No tables of ours yet: `upgrade head` creates them. A service with no main schema (no
      baseline, no main_tables) always gets here or to the refusal below.
    - No version table and exactly main's tables (the server today): stamp the baseline, then
      `upgrade head`, which then runs only the revisions after it.
    - A version table: `upgrade head`, which does nothing when there is nothing new.
    - Anything else: UnknownSchemaState. Guessing would risk the data.

    The stamp needs both a baseline and tables to match. An empty schema is never stamped: stamping
    it would record revisions whose tables do not exist.
    """
    with migration_lock(engine):
        config = config or alembic_config(alembic_ini)
        config.attributes["engine"] = engine
        names = set(inspect(engine).get_table_names(schema=schema))
        if VERSION_TABLE not in names:
            tables = names - ignored_tables
            if baseline is not None and tables and tables == main_tables:
                command.stamp(config, baseline)
            elif tables:
                raise UnknownSchemaState(
                    f"The {schema} schema has tables that are not its migrations' tables and "
                    f"have no version table: {sorted(tables)}. Not migrating: fix it by hand."
                )
        command.upgrade(config, "head")


def run_migrate_cli(
    migrate: Callable[[Engine], None], *, database_url: Callable[[], str], done: str
) -> int:
    """The migrate script's entry point. Returns the exit code: 0 at head, 1 when a migration fails.

    The traceback shows the failing migration. Nothing printed here includes the database URL.
    """
    engine = make_engine(database_url())
    try:
        migrate(engine)
    except Exception:
        traceback.print_exc()
        print("Migration failed. The failing migration was rolled back.", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(done)
    return 0


def recorded_revisions(engine: Engine, schema: str) -> list[str]:
    """The revisions Alembic has recorded in the schema, in order. Used by the tests."""
    with engine.connect() as connection:
        return list(connection.scalars(text(f"SELECT version_num FROM {schema}.{VERSION_TABLE}")))


def schema_differences(
    engine: Engine,
    metadata: MetaData,
    *,
    schema: str,
    include_name: Callable[[str | None, str, dict[str, Any]], bool],
) -> list[Any]:
    """Every difference between the models and the database, as Alembic's autogenerate sees it.

    An empty list means `alembic check` would find nothing new. Used by the tests.
    """
    with engine.connect() as connection:
        migration_context = MigrationContext.configure(
            connection,
            opts={
                "include_schemas": True,
                "include_name": include_name,
                "version_table_schema": schema,
            },
        )
        return compare_metadata(migration_context, metadata)
