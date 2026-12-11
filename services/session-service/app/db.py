"""Database models for the session schema (Postgres).

Only this service reads or writes the `session` schema. Other services call its API instead. The
tables are made by the Alembic migrations in migrations/versions/, never by the app: the models
here must match the migrations (`alembic check` in CI).
"""

from __future__ import annotations

import os
import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    create_engine,
    false,
)
from sqlalchemy.engine import Engine

from wingmate_common.migrations import autogenerate_filter
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SCHEMA = "session"


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA)


class User(Base):
    """One account. Only birth_year is stored; the full birth date is used for the 18+ check."""

    __tablename__ = "user"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True)  # always stored lowercase
    password_hash: Mapped[str] = mapped_column(Text)
    birth_year: Mapped[int] = mapped_column(Integer)
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    terms_version: Mapped[str] = mapped_column(String(32))
    is_synthetic: Mapped[bool] = mapped_column(Boolean, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Set when the user asks to delete the account. Every write is refused from then on; the
    # delete itself can be retried until the row goes.
    deleting_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # The demo flag for Premium. There is no payment behind it; it is set by hand for the demo.
    is_premium: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Reminder emails are on: set by the box at signup or by PATCH /me/email-preferences. Accepting
    # the Terms never sets it. Reminders go out only while this is true.
    reminder_consent: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # The UI choices (app.preferences): the address form the persona uses, the world and the avatar.
    # Set at signup or by PATCH /me/preferences. Migration 004 adds them with these defaults.
    address_form: Mapped[str] = mapped_column(String(1), default="p", server_default="p")
    theme: Mapped[str] = mapped_column(String(16), default="aurora", server_default="aurora")
    avatar: Mapped[str] = mapped_column(String(16), default="orb", server_default="orb")
    # The name the user chose (optional, 1 to 40 characters, stripped). The app shows it and nothing
    # else: it is never sent to the persona, the classifier, insight-service or Langfuse.
    display_name: Mapped[str | None] = mapped_column(String(40), default=None)
    # The tutorial is finished or skipped. False until PATCH /me/preferences sets it to true.
    onboarding_done: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # When the user last asked for a progress email (migration 006). The address is given to
    # insight-service only once this is set, and the talk weeks counted now are the mark the next
    # email is measured from (app.progress). NULL until the first request.
    progress_email_consent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )


class Week(Base):
    """One user's budget window. It starts at local midnight on starts_on and lasts 7 days.

    seconds_used never goes above the 50-minute budget. closed_at is set when the budget is used up.
    """

    __tablename__ = "week"
    __table_args__ = (UniqueConstraint("user_id", "starts_on"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("session.user.id"), index=True)
    starts_on: Mapped[date] = mapped_column(Date)
    seconds_used: Mapped[int] = mapped_column(Integer, default=0)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # The 10-minute notice is shown once per week; this is set when it is shown.
    time_notice_shown: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )


class Part(Base):
    """One sitting within a week. All parts of a week share langgraph_thread_id.

    last_activity_at is empty until the first message.
    """

    __tablename__ = "part"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'paused', 'closed')", name="part_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    week_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("session.week.id"), index=True)
    langgraph_thread_id: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    seconds: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="active")
    # Set while the part is in crisis (after a safety stop). Recorded messages add 0 seconds then.
    crisis_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # Once a check-in lands in the careful band, this stays on for the rest of the part.
    careful_mode: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class RiskAlert(Base):
    """One safety outcome that stopped or redirected a conversation.

    Holds the level and the time only. Never the message text or the classifier's reasoning.
    The level is unclassified when the classifier failed.
    """

    __tablename__ = "risk_alert"
    __table_args__ = (
        CheckConstraint(
            "level IN ('none', 'history', 'current', 'imminent', 'unclassified')",
            name="risk_alert_level",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("session.user.id"), index=True)
    part_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("session.part.id"), index=True)
    level: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Citation(Base):
    """One source a reply cited. Ids only: the title and excerpt live in the thread, on the reply.

    research_doc_id points into knowledge-service's schema, so there is no foreign key across
    services. memory_key is the key of one of the user's memories. The questionnaire is background
    and is never cited.
    """

    __tablename__ = "citation"
    __table_args__ = (
        CheckConstraint("kind IN ('research', 'memory', 'web')", name="citation_kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    part_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("session.part.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    research_doc_id: Mapped[int | None] = mapped_column(Integer, default=None)
    memory_key: Mapped[str | None] = mapped_column(String(64), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def make_engine(database_url: str) -> Engine:
    # Lazy: creating the engine does not connect, so importing the app needs no database.
    # hide_parameters: a failed statement's error never shows its parameters, which can hold user
    # text. The logs and the error responses then carry the SQL only.
    return create_engine(database_url, pool_pre_ping=True, hide_parameters=True)


def database_url_from_env() -> str:
    """The database for the migrate script and the drift check. Compose sets it; no default."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url


# The tables LangGraph's checkpointer and memory store create in the session schema through their
# own setup(). Alembic and the drift check leave them alone.
LANGGRAPH_TABLES = frozenset(
    {
        "checkpoints",
        "checkpoint_blobs",
        "checkpoint_writes",
        "checkpoint_migrations",
        "store",
        "store_vectors",
        "store_migrations",
        "vector_migrations",
    }
)


# Autogenerate looks at the session tables only: not other schemas, not LangGraph's.
include_in_autogenerate = autogenerate_filter(SCHEMA, ignored_tables=LANGGRAPH_TABLES)
