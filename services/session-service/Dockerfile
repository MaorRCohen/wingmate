# Build context is services/ (see docker-compose.yml), so shared code can be copied in.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/shared

WORKDIR /app

RUN useradd --create-home --uid 10001 wingmate

COPY session-service/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY shared/ /app/shared/
COPY session-service/app/ /app/app/
# The migrate script (python -m app.migrate) runs these before the service starts. The drift check
# (scripts/schema_drift.py) is run on the server by hand; it is read-only.
COPY session-service/alembic.ini ./alembic.ini
COPY session-service/migrations/ ./migrations/
COPY session-service/scripts/schema_drift.py ./scripts/schema_drift.py
# The eval set, read by scripts/eval_classifier.py (run through the container's stdin).
COPY knowledge-service/data/eval_queries.json /app/data/eval_queries.json

USER wingmate
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
