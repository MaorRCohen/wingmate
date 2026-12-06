# Build context is services/ (see docker-compose.yml). The service and the shared package sit side
# by side, so the requirements resolve ../shared exactly as on a developer machine and in CI.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --create-home --uid 10001 wingmate

WORKDIR /app/knowledge-service

# The same install as locally and in CI: pip from this directory, reading requirements.txt.
COPY shared/ /app/shared/
COPY knowledge-service/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY knowledge-service/app/ ./app/
COPY knowledge-service/data/ ./data/
# The migrate script (python -m app.migrate) runs these before the service starts.
COPY knowledge-service/alembic.ini ./alembic.ini
COPY knowledge-service/migrations/ ./migrations/

USER wingmate
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
