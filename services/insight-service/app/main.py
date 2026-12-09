"""insight-service entrypoint. Settings come from the environment (see .env.example)."""

from datetime import UTC, datetime, timedelta

from app.bedrock import bedrock_runtime_client
from app.db import database_url_from_env, make_engine
from app.factory import SERVICE_NAME, create_insight_app
from app.heartbeat import Heartbeat
from app.mailer import mailer_for
from app.model import BedrockSummaryModel
from app.progress_email import ProgressEmails
from app.progress_text import BedrockTextModel
from app.reminders import Reminders
from app.session_client import SessionClient
from app.settings import Settings
from app.summaries import SummaryService
from app.tracing import ProgressTracing, ReminderTracing, SummaryTracing
from app.weeks import WeekService


def utc_now() -> datetime:
    return datetime.now(UTC)


settings = Settings()
engine = make_engine(database_url_from_env())
sessions = SessionClient(settings.session_url, timeout_s=settings.session_timeout_s)
summaries = SummaryService(
    engine=engine,
    sessions=sessions,
    model=BedrockSummaryModel(
        bedrock_runtime_client(settings.aws_region, settings.summary_timeout_s),
        model_id=settings.summary_model_id,
    ),
    tracer=SummaryTracing.from_settings(settings),
    clock=utc_now,
)
weeks = WeekService(engine=engine, sessions=sessions, summaries=summaries, clock=utc_now)
mailer = mailer_for(settings)
reminders = Reminders(
    engine=engine,
    sessions=sessions,
    mailer=mailer,
    clock=utc_now,
    tracer=ReminderTracing.from_settings(settings),
)
progress = ProgressEmails(
    engine=engine,
    sessions=sessions,
    mailer=mailer,
    model=BedrockTextModel(
        bedrock_runtime_client(settings.aws_region, settings.progress_timeout_s),
        model_id=settings.progress_model_id,
    ),
    tracer=ProgressTracing.from_settings(settings),
    clock=utc_now,
)
heartbeat = Heartbeat(
    summaries=summaries,
    weeks=weeks,
    sessions=sessions,
    clock=utc_now,
    window=timedelta(days=settings.heartbeat_window_days),
    reminders=reminders,
    progress=progress,
)
app = create_insight_app(
    engine,
    summaries=summaries,
    weeks=weeks,
    progress=progress,
    heartbeat=heartbeat,
    heartbeat_interval_s=settings.heartbeat_interval_s,
)

__all__ = ["SERVICE_NAME", "app"]
