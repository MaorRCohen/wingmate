"""Database models for the session schema (Postgres).

Only this service reads or writes the `session` schema. Other services call its API instead.
"""

from __future__ import annotations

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
from sqlalchemy import text as sql_text
from sqlalchemy.engine import Engine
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
    return create_engine(database_url, pool_pre_ping=True)


# Columns added after their table first existed. create_all only creates missing tables, so each
# added column is also added here, with IF NOT EXISTS: an older server database keeps its rows and
# gets the column with its default. A constant default is added without rewriting the table.
ADDED_COLUMNS = (
    f'ALTER TABLE {SCHEMA}."user" ADD COLUMN IF NOT EXISTS deleting_at timestamptz',
    f'ALTER TABLE {SCHEMA}."user" ADD COLUMN IF NOT EXISTS is_premium boolean NOT NULL '
    "DEFAULT false",
    f"ALTER TABLE {SCHEMA}.week ADD COLUMN IF NOT EXISTS time_notice_shown boolean NOT NULL "
    "DEFAULT false",
)


def create_schema(engine: Engine) -> None:
    """Create the schema and all tables, and add any column an older database lacks. Safe to run
    on every start.

    The pgvector extension goes into public, the same place knowledge-service puts it. The store
    looks for it on the search path, and the store's own setup must not create a second copy in
    this schema.
    """
    with engine.begin() as connection:
        connection.execute(sql_text(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}"))
        connection.execute(sql_text("CREATE EXTENSION IF NOT EXISTS vector SCHEMA public"))
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        for statement in ADDED_COLUMNS:
            connection.execute(sql_text(statement))
