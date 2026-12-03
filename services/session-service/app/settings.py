"""session-service settings. Defaults live here in code; environment variables override them.

An empty environment value counts as unset, so a blank line in .env keeps the default.
Secrets have no default: an empty value means "not configured".
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True)

    # Bedrock inference profile ids. The bare id without the "us." prefix fails.
    chat_model_id: str = "us.anthropic.claude-haiku-5-5"
    embed_model_id: str = "amazon.titan-embed-text-v2:0"
    aws_region: str = "us-east-1"
    idle_cap_minutes: int = 3
    # The weekly reset is counted in this zone: each week starts at 00:00 on the signup weekday.
    week_timezone: str = "Asia/Jerusalem"

    # Safety: the classifier reads the message with this many recent messages before it.
    safety_context_messages: int = 6
    # The classifier call gives up after this many seconds. A failure takes the fail-safe path.
    safety_timeout_s: float = 5.0
    # Check-in scores: 0 to checkin_help_max keep the help screen, up to checkin_careful_max turn on
    # careful mode, and anything above that is normal. Design defaults: a clinician sets them.
    checkin_help_max: int = 3
    checkin_careful_max: int = 6

    # Postgres for the session schema. Compose sets DATABASE_URL to the postgres service.
    database_url: str = "postgresql+psycopg://localhost:5432/wingmate"
    # Secure cookies need HTTPS. The demo runs on plain HTTP, so this stays off by default.
    cookie_secure: bool = False

    jwt_secret: str = ""
    internal_token: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    # Compose service names and the port every service listens on.
    knowledge_url: str = "http://knowledge-service:8000"
    insight_url: str = "http://insight-service:8000"
