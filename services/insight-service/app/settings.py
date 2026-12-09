"""insight-service settings. Defaults live in code; any of them can be overridden by the environment
(the .env file in docker-compose). An empty value counts as unset, so the default applies."""

from typing import Literal, Self

from pydantic import model_validator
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

    # The progress email's texts: the same model, a model id and time limit of their own.
    progress_model_id: str = "us.anthropic.claude-haiku-5-5"
    progress_timeout_s: float = 20.0

    # The heartbeat asks session for parts paused or closed in this many days, every interval.
    # An interval of 0 turns the heartbeat off (tests run with it off).
    heartbeat_interval_s: float = 3600.0
    heartbeat_window_days: int = 14

    # Email (reminders). "log" (the default) writes a line and sends nothing; "ses" sends through
    # Amazon SES from MAIL_FROM, a verified sender; "fake" keeps the emails in memory (tests).
    mail_mode: Literal["log", "ses", "fake"] = "log"
    mail_from: str = ""
    mail_timeout_s: float = 10.0

    # Langfuse: off without both keys. Counts only are sent (see app/tracing.py).
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    @model_validator(mode="after")
    def ses_needs_a_sender(self) -> Self:
        if self.mail_mode == "ses" and not self.mail_from:
            raise ValueError("MAIL_FROM must be set when MAIL_MODE is ses")
        return self
