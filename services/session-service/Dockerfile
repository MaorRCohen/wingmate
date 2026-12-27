# Build context is services/ (see docker-compose.yml). Three stages:
#   web      builds the web UI (services/web) into dist/, with the pinned Node image.
#   builder  makes the wheel of the shared package with the locked build tool.
#   runtime  installs the locked third-party packages and that one wheel, and nothing else. It copies
#            in the built web UI, so session-service serves it on the same origin as the API.

# node:22-slim
FROM node:26-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e AS web

WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
# Lifecycle scripts are off (supply-chain safety). Vite and Tailwind ship their native binaries as
# optional packages, so no install script is needed.
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY web/ ./
RUN npm run build

# python:3.12-slim
FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a AS builder

# uv 0.13.6
COPY --from=ghcr.io/astral-sh/uv@sha256:af22a52f5eafef3d78e551599d405c02df61919d18028f0cea8eda93bc9986d0 /uv /usr/local/bin/uv
COPY shared/ /src/shared/
RUN uv venv --python 3.12 /build \
    && uv pip install --python /build/bin/python --require-hashes --only-binary :all: -r /src/shared/pylock.toml \
    && uv build --wheel --no-build-isolation --python /build/bin/python --out-dir /dist /src/shared

# python:3.12-slim
FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --create-home --uid 10001 wingmate

WORKDIR /app/session-service

COPY --from=builder /dist/ /tmp/wheels/
COPY session-service/requirements.lock ./requirements.lock
RUN pip install --no-cache-dir --require-hashes --only-binary :all: -r requirements.lock \
    && pip install --no-cache-dir --no-deps --only-binary :all: /tmp/wheels/wingmate_common-0.1.0-py3-none-any.whl \
    && rm -rf /tmp/wheels

COPY session-service/app/ ./app/
COPY session-service/alembic.ini ./alembic.ini
COPY session-service/migrations/ ./migrations/
COPY session-service/scripts/schema_drift.py ./scripts/schema_drift.py
COPY knowledge-service/data/eval_queries.json ./data/eval_queries.json
# The web UI's build (WEB_DIST_DIR defaults to this path; see app/settings.py)
COPY --from=web /app/web/dist/ ./web/

USER wingmate
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
