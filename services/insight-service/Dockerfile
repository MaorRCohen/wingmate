# Build context is services/ (see docker-compose.yml). The service and the shared package sit side
# by side, so the requirements resolve ../shared exactly as on a developer machine and in CI.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --create-home --uid 10001 wingmate

WORKDIR /app/insight-service

# The same install as locally and in CI: pip from this directory, reading requirements.txt.
COPY shared/ /app/shared/
COPY insight-service/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY insight-service/app/ ./app/

USER wingmate
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
