"""session-service entrypoint. Settings come from the environment (see .env.example)."""

from app.clock import utc_now
from app.db import make_engine
from app.factory import SERVICE_NAME, create_session_app
from app.insight_client import InsightClient
from app.settings import Settings

settings = Settings()
app = create_session_app(
    engine=make_engine(settings.database_url),
    settings=settings,
    clock=utc_now,
    insight=InsightClient(settings.insight_url),
)

__all__ = ["SERVICE_NAME", "app"]
