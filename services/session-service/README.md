# session-service

Owns the `session` schema (Postgres). The migrations in `migrations/versions/` are the only source of that schema: the app never creates tables. LangGraph's checkpointer and memory store create their own tables in the same schema when the app starts; Alembic and the drift check leave those alone (`LANGGRAPH_TABLES` in `app/db.py`).

Revisions: `001_baseline` is main's schema as the server has it (the EC2 database is stamped at it, not re-created). `002_time_notice_and_premium` adds `user.is_premium` and `week.time_notice_shown`. `003_reminder_consent` adds `user.reminder_consent` (the reminder box at signup, or PATCH `/me/email-preferences`). `user.deleting_at` is in the baseline, because main already has it. `004_ui_preferences` adds `user.address_form`, `user.theme` and `user.avatar` (the UI choices, PATCH `/me/preferences`).

## Setup

From the repository root, once: `scripts/build_shared.sh` builds wingmate_common into `services/shared/dist/`, with the locked build tool. Then, from the service directory, the same commands as CI and the Dockerfile:

```
python -m venv .venv
.venv/bin/pip install --require-hashes --only-binary :all: -r requirements-dev.lock
.venv/bin/pip install --no-deps --only-binary :all: ../shared/dist/wingmate_common-0.1.0-py3-none-any.whl
```

The first installs the third-party packages, pinned to exact versions and sha256 hashes (`requirements-dev.lock`; the runtime `requirements.lock` is what the Dockerfile installs). The second installs our own package, the wheel built from this repo. Dependencies change only through `scripts/lock_deps.sh` (from the repository root, with uv 0.13.6), which regenerates every lock. CI runs `scripts/lock_deps.sh --check`.

## Creating and running a migration

1. Change the model in `app/db.py`, then run `alembic revision --rev-id 003_short_name -m "what changed"` here.
2. Write `upgrade()` and `downgrade()` by hand, with the literal schema name `session`. Use `ADD COLUMN IF NOT EXISTS` for a column that may already be there on a server. Never import app code in a revision, and never edit a revision that has run on the server.
3. If the revision changes the schema, list its new columns in `EXPECTED_BY_002` in `app/schema_snapshot.py`. The drift check compares the live schema with `001_baseline` and reports anything not listed there.
4. Check it on a throwaway Postgres: `DATABASE_URL=<url> python -m app.migrate`, then the same with `alembic check`. It must report no new operations.
5. `docker compose up --build` runs the `session-migrate` service first, and `session-service` starts only after it exits 0. Each deploy takes a `pg_dump` backup before that.
6. `TEST_DATABASE_URL=<url> pytest` covers the migrations, the lock and the drift check.

The migrate script (`app/migrate.py`) holds one Postgres advisory lock for the whole run (`wingmate_common/migrations.py`), so two runs never overlap. Each migration runs in its own transaction: a failed one is rolled back and the ones before it stay. The script stamps a schema that has exactly main's five tables and no version table at `001_baseline`. It stops, with an error, on any other partial state.

## Checking the live schema (read-only)

On the server:

```
docker compose exec session-service python scripts/schema_drift.py
```

It prints the recorded revision and every difference from `001_baseline`, each marked as covered by a revision or not (`EXPECTED_BY_002` in `app/schema_snapshot.py` lists what 002 and later add). Exit 0: nothing outside those. Exit 1: a difference no revision explains. Exit 2: the check could not run. The transaction is read-only, so the check writes nothing.

## Rehearsing a deploy on a real backup

On your machine, from the repository root, with the commit you are about to deploy checked out (the deploy builds the commit that triggered it, on `main`; until a branch is merged, that is the branch):

```
WINGMATE_HOST=ubuntu@<server-address> scripts/rehearse_migration.sh
```

It copies the newest backup, restores it into a temporary container, runs the three migrate scripts (session, knowledge, insight), prints the row counts of the three schemas before and after, and deletes the container and the copy. The copy holds real users' data; the script deletes it when it ends.

## Restoring a backup

Restoring replaces the data in place. Take a fresh backup first (every deploy does this). The restore drops the `session`, `knowledge` and `insight` schemas first, so no table from a newer migration survives an older backup. The dump holds all three schemas, so the restore covers all three.

On the server, in `~/wingmate`:

```
docker compose stop session-service insight-service knowledge-service
docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "DROP SCHEMA IF EXISTS session CASCADE; DROP SCHEMA IF EXISTS knowledge CASCADE; DROP SCHEMA IF EXISTS insight CASCADE;"'
docker compose exec -T postgres sh -c 'pg_restore --no-owner --no-acl -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < ~/backups/wingmate-<timestamp>.dump
docker compose run --rm session-migrate
docker compose run --rm knowledge-migrate
docker compose run --rm insight-migrate
docker compose up -d
```

The session and knowledge steps were tested on a local pgvector container with the same commands, using `docker exec` in place of `docker compose exec`, against a dump of main's schema with rows in both services. A junk row added after the first migration was gone after the restore, the dump's rows were back, and both migrations reached head. That test ran before the insight schema was added to these steps: the insight steps (the drop, `insight-migrate` and its row counts in `scripts/rehearse_migration.sh`) have not been run yet. Run `scripts/rehearse_migration.sh` on a fresh backup before relying on them.
