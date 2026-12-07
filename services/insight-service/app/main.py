"""insight-service entrypoint. Settings come from the environment (see .env.example)."""

from app.db import database_url_from_env, make_engine
from app.factory import SERVICE_NAME, create_insight_app

app = create_insight_app(make_engine(database_url_from_env()))

__all__ = ["SERVICE_NAME", "app"]
