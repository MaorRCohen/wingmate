"""insight-service settings. Defaults live in code; any of them can be overridden by the environment
(the .env file in docker-compose). An empty value counts as unset, so the default applies."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True)

    # Where session-service's /internal API is. Set SESSION_URL in .env to override.
    session_url: str = "http://session-service:8000"
    session_timeout_s: float = 10.0

    # The Bedrock inference profile for the summary, and its time limit. No temperature is sent.
    summary_model_id: str = "us.anthropic.claude-haiku-5-5"
    aws_region: str = "us-east-1"
    summary_timeout_s: float = 20.0

    # The heartbeat asks session for parts paused or closed in this many days, every interval.
    # An interval of 0 turns the heartbeat off (tests run with it off).
    heartbeat_interval_s: float = 3600.0
    heartbeat_window_days: int = 14

    # Langfuse: off without both keys. Counts only are sent (see app/tracing.py).
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"
