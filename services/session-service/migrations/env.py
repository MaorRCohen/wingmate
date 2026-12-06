"""Alembic environment for the session schema.

The URL comes from DATABASE_URL, never from alembic.ini. app/migrate.py passes its own engine in
config.attributes, so the migrate script and the tests use the same code path as the CLI.

Each migration runs in its own transaction: a migration that fails is rolled back, and the ones
before it stay applied. The version table lives in the session schema, so the schema is created
first, in its own transaction.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.db import SCHEMA, Base, database_url_from_env, include_in_autogenerate, make_engine

config = context.config
target_metadata = Base.metadata

# Logging is set up for the CLI only. The migrate script manages its own output.
if config.config_file_name is not None and config.attributes.get("engine") is None:
    fileConfig(config.config_file_name)

if context.is_offline_mode():
    raise RuntimeError("Offline (SQL script) mode is not supported. Migrate the live database.")


def run_migrations_online() -> None:
    engine: Engine | None = config.attributes.get("engine")
    if engine is not None:
        _run(engine)
        return
    engine = make_engine(database_url_from_env())
    try:
        _run(engine)
    finally:
        engine.dispose()


def _run(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}"))
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            version_table_schema=SCHEMA,
            include_schemas=True,
            include_name=include_in_autogenerate,
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
