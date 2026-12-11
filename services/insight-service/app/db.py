"""Database models for the insight schema (Postgres).

Only this service reads or writes the `insight` schema. The tables are made by the Alembic
migrations in migrations/versions/, never by the app: the models here must match the migrations
(`alembic check` in CI).

Ids that come from other services (part, week, user) are plain UUIDs without a foreign key: those
rows live in the session schema, and a cross-schema key would tie the two services together.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    create_engine,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from wingmate_common.migrations import autogenerate_filter

SCHEMA = "insight"
DEFAULT_DATABASE_URL = "postgresql+psycopg://localhost:5432/wingmate"


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA)


class PartSummary(Base):
    """One summary per paused part, written when the part is paused (PR 6)."""

    __tablename__ = "part_summary"
    __table_args__ = (
        UniqueConstraint("part_id", name="uq_part_summary_part_id"),
        Index("ix_part_summary_week_id", "week_id"),
        Index("ix_part_summary_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    part_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    week_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    topics: Mapped[str] = mapped_column(Text)
    # Feeling ids from wingmate_common.feelings (a closed list).
    feelings: Mapped[list[str]] = mapped_column(ARRAY(Text))
    helped_cards: Mapped[list[int]] = mapped_column(ARRAY(Integer))
    not_helped_cards: Mapped[list[int]] = mapped_column(ARRAY(Integer))
    user_tips: Mapped[list[str]] = mapped_column(ARRAY(Text))
    # True when the summary was made without the model (the fallback when it failed).
    skipped_llm: Mapped[bool] = mapped_column(Boolean)
    # Up to two strengths the model saw in the part: [{"id": ..., "how": ...}]. The id is from
    # wingmate_common.strengths. "how" is internal only: never in an email, the app or Langfuse.
    strengths: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class WeekTask(Base):
    """The one small real-world task agreed for a week. Its status is open, done or skipped."""

    __tablename__ = "week_task"
    __table_args__ = (
        UniqueConstraint("week_id", name="uq_week_task_week_id"),
        CheckConstraint("status IN ('open', 'done', 'skipped')", name="status_valid"),
        Index("ix_week_task_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    week_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))
    # The user's own words about how the task went, when they said (see the report route).
    user_report: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DeletedUser(Base):
    """A tombstone: the user asked to delete the account. Nothing is written for this user after
    it: every insert checks this table in the same transaction (see app.tombstone)."""

    __tablename__ = "deleted_user"

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    deleted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EmailOutbox(Base):
    """One outgoing email, decided by the heartbeat and sent when its send window comes.

    The address is never stored here: it is read from session-service when the email is sent. The
    body is fixed when the row is made. A row is pending until it is sent, skipped (the rules no
    longer allow it), or failed (every attempt failed). One reminder per user per day at most:
    period_key is that day, and the unique key makes a second row for the same day a no-op.
    """

    __tablename__ = "email_outbox"
    __table_args__ = (
        UniqueConstraint("user_id", "kind", "period_key", name="uq_email_outbox_user_kind_period"),
        CheckConstraint("kind IN ('reminder', 'progress')", name="kind_valid"),
        CheckConstraint("status IN ('pending', 'sent', 'failed', 'skipped')", name="status_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(String(16))
    period_key: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16))
    attempts: Mapped[int] = mapped_column(Integer)
    body_text: Mapped[str] = mapped_column(Text)
    # The HTML version of a progress email (tables and inline styles). NULL for a reminder.
    body_html: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class WeekSummary(Base):
    """One summary per week, written when the week closes (PR 6)."""

    __tablename__ = "week_summary"
    __table_args__ = (
        UniqueConstraint("week_id", name="uq_week_summary_week_id"),
        Index("ix_week_summary_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    week_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    feelings: Mapped[list[str]] = mapped_column(ARRAY(Text))
    helped_cards: Mapped[list[int]] = mapped_column(ARRAY(Integer))
    not_helped_cards: Mapped[list[int]] = mapped_column(ARRAY(Integer))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def database_url_from_env() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def make_engine(database_url: str) -> Engine:
    # Lazy: creating the engine does not connect, so importing the app needs no database.
    # hide_parameters: a failed statement's error never shows its parameters, which can hold user
    # text. The logs and the error responses then carry the SQL only.
    return create_engine(database_url, pool_pre_ping=True, hide_parameters=True)


# Autogenerate looks at the insight schema only (see wingmate_common.migrations).
include_in_autogenerate = autogenerate_filter(SCHEMA)
