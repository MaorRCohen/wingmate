# Build context is services/ (see docker-compose.yml). The service and the shared package sit side
# by side, so the requirements resolve ../shared exactly as on a developer machine and in CI.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --create-home --uid 10001 wingmate

WORKDIR /app/knowledge-service

COPY shared/ /app/shared/

# The same two installs as locally and in CI (see the service README): the locked third-party
# packages, with hashes and binary wheels only; then our own package from ../shared.
COPY knowledge-service/requirements.lock ./requirements.lock
RUN pip install --no-cache-dir --require-hashes --only-binary :all: -r requirements.lock \
    && pip install --no-cache-dir --no-deps --no-build-isolation ../shared

COPY knowledge-service/app/ ./app/
COPY knowledge-service/data/ ./data/
# The migrate script (python -m app.migrate) runs these before the service starts.
COPY knowledge-service/alembic.ini ./alembic.ini
COPY knowledge-service/migrations/ ./migrations/

USER wingmate
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
