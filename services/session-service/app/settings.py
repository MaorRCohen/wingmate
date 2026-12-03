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

    jwt_secret: str = ""
    internal_token: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    # Compose service names and the port every service listens on.
    knowledge_url: str = "http://knowledge-service:8000"
    insight_url: str = "http://insight-service:8000"
