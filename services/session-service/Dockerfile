# Build context is services/ (see docker-compose.yml). The service and the shared package sit side
# by side, so the requirements resolve ../shared exactly as on a developer machine and in CI.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --create-home --uid 10001 wingmate

WORKDIR /app/session-service

# The same install as locally and in CI: pip from this directory, reading requirements.txt.
COPY shared/ /app/shared/
COPY session-service/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY session-service/app/ ./app/
# The migrate script (python -m app.migrate) runs these before the service starts.
COPY session-service/alembic.ini ./alembic.ini
COPY session-service/migrations/ ./migrations/
# The drift check (scripts/schema_drift.py) is run on the server by hand; it is read-only.
COPY session-service/scripts/schema_drift.py ./scripts/schema_drift.py
# The eval set, read by scripts/eval_classifier.py from data/ in the working directory.
COPY knowledge-service/data/eval_queries.json ./data/eval_queries.json

USER wingmate
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
