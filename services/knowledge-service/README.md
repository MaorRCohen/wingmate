# knowledge-service

Owns the `knowledge` schema (Postgres + pgvector). The migrations in `migrations/versions/` are the only source of that schema; the app never creates tables.

## Setup

From the repository root, once: `scripts/build_shared.sh` builds wingmate_common into `services/shared/dist/`, with the locked build tool. Then, from the service directory, the same commands as CI and the Dockerfile:

```
python -m venv .venv
.venv/bin/pip install --require-hashes --only-binary :all: -r requirements-dev.lock
.venv/bin/pip install --no-deps --only-binary :all: ../shared/dist/wingmate_common-0.1.0-py3-none-any.whl
```

The first installs the third-party packages, pinned to exact versions and sha256 hashes (`requirements-dev.lock`; the runtime `requirements.lock` is what the Dockerfile installs). The second installs our own package, the wheel built from this repo. Dependencies change only through `scripts/lock_deps.sh` (from the repository root, with uv 0.13.6), which regenerates every lock. CI runs `scripts/lock_deps.sh --check`.

## Creating and running a migration

1. Change the model in `app/db.py`, then run `alembic revision --rev-id 004_short_name -m "what changed"` here.
2. Write `upgrade()` and `downgrade()` by hand, with the literal schema name `knowledge`. Never import app code there, and never edit a revision that has run on the server.
3. Check it on a throwaway Postgres: `DATABASE_URL=<url> python -m app.migrate`, then the same with `alembic check` (it must report no new operations).
4. `docker compose up --build` runs the `knowledge-migrate` service first. Each deploy takes a `pg_dump` backup before that.
5. `TEST_DATABASE_URL=<url> pytest` covers the migrations too (`tests/test_migrations.py`).

## Research search

Embeddings are Cohere Embed multilingual v3 (`wingmate_common/embeddings.py`). Cards and their phrasings are documents; queries are queries. A card's score is the better of its own vector and its best phrasing. The eval set is `data/eval_queries.json`. To measure, run `scripts/eval_search.py` in the container (see the header of that file). It suggests a threshold and changes nothing.
