"""insight-service: summaries, weekly jobs and emails (skeleton only)."""

from wingmate_common import create_app

from app.internal_api import router as internal_router

SERVICE_NAME = "insight-service"

app = create_app(SERVICE_NAME)
app.include_router(internal_router)
