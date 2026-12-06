"""Alembic environment for the knowledge schema. The logic is shared: wingmate_common.migrations."""

from wingmate_common.migrations import run_alembic_env

from app.db import SCHEMA, Base, database_url_from_env, include_in_autogenerate

run_alembic_env(
    schema=SCHEMA,
    target_metadata=Base.metadata,
    include_name=include_in_autogenerate,
    database_url=database_url_from_env,
)
