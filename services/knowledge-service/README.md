# knowledge-service

Owns the `knowledge` schema (Postgres + pgvector). The migrations in `migrations/versions/` are the only source of that schema; the app never creates tables.

## Creating and running a migration

1. Change the model in `app/db.py`, then run `alembic revision --rev-id 003_short_name -m "what changed"` here.
2. Write `upgrade()` and `downgrade()` by hand, with the literal schema name `knowledge`. Never import app code there, and never edit a revision that has run on the server.
3. Check it on a throwaway Postgres: `DATABASE_URL=<url> python -m app.migrate`, then `DATABASE_URL=<url> alembic check` (it must report no new operations).
4. `docker compose up --build` runs the `knowledge-migrate` service first. Each deploy takes a `pg_dump` backup before that.
5. `TEST_DATABASE_URL=<url> pytest` covers the migrations too (`tests/test_migrations.py`).
