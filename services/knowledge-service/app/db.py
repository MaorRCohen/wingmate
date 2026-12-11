"""Database models for the knowledge schema (Postgres + pgvector).

Only this service reads or writes the `knowledge` schema. Other services call its API instead.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.engine import Engine

from wingmate_common.migrations import autogenerate_filter
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.embeddings import EMBEDDING_DIM

SCHEMA = "knowledge"
DEFAULT_DATABASE_URL = "postgresql+psycopg://localhost:5432/wingmate"


def utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA)


class Question(Base):
    __tablename__ = "question"
    __table_args__ = (CheckConstraint("depth IN ('short', 'deeper')", name="depth_valid"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order: Mapped[int] = mapped_column(Integer, unique=True)
    # The same question in the three address forms: masculine, feminine, plural or neutral. The
    # API returns one of them, chosen by the caller (see app/service.py question_text).
    text_m: Mapped[str] = mapped_column(Text)
    text_f: Mapped[str] = mapped_column(Text)
    text_p: Mapped[str] = mapped_column(Text)
    depth: Mapped[str] = mapped_column(String(16))
    is_required: Mapped[bool] = mapped_column(Boolean)
    # The question's number in the source list it was loaded from (app/questions_he.json).
    source_no: Mapped[int] = mapped_column(Integer)


class Answer(Base):
    __tablename__ = "answer"
    __table_args__ = (UniqueConstraint("user_id", "question_id", name="uq_answer_user_question"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question.id"))
    text: Mapped[str] = mapped_column(Text)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ResearchDoc(Base):
    """One row per research card (see app/research_library.py). The finding is what gets cited.

    The card columns are nullable, so a row without a card_id is allowed by the schema. The library
    load removes any such row, so every row a search returns is a card.
    """

    __tablename__ = "research_doc"
    __table_args__ = (
        Index(
            "ix_research_doc_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("ix_research_doc_types", "types", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    card_id: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True)
    title: Mapped[str] = mapped_column(Text)
    # The older response fields, filled from the card: publisher from the source labels, url from
    # the first source, topic from the first tag, chunk_text from the finding.
    publisher: Mapped[str] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The structured level, high, medium or low: what session-service ranks by.
    evidence_level: Mapped[str] = mapped_column(Text)
    topic: Mapped[str] = mapped_column(Text)
    chunk_text: Mapped[str] = mapped_column(Text)
    kind: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sources: Mapped[list[dict] | None] = mapped_column(JSONB, nullable=True)
    read: Mapped[str | None] = mapped_column(String(16), nullable=True)
    license: Mapped[str | None] = mapped_column(String(32), nullable=True)
    finding: Mapped[str | None] = mapped_column(Text, nullable=True)
    agent_can_offer: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    # The Hebrew explanation of the evidence, as written. Not used for ranking.
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    study_design: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sample_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    n_studies: Mapped[int | None] = mapped_column(Integer, nullable=True)
    types: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    mention_to_user: Mapped[str | None] = mapped_column(Text, nullable=True)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    # The model that made the embedding. Search ignores a card whose model is not the current one,
    # and the loader embeds it again. NULL (rows from before this column) counts as another model.
    embed_model: Mapped[str | None] = mapped_column(Text, nullable=True)


class CardPhrasing(Base):
    """A way a user talks about a card's topic. A card's search score is the best of its own
    vector and its phrasings' vectors (see KnowledgeService.search). Loaded from the cards file."""

    __tablename__ = "card_phrasing"
    __table_args__ = (UniqueConstraint("card_id", "text", name="uq_card_phrasing_card_text"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    card_id: Mapped[int] = mapped_column(
        ForeignKey("research_doc.card_id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    embed_model: Mapped[str | None] = mapped_column(Text, nullable=True)


class AnswerFinding(Base):
    """The research chunks mapped to one answer. Deleted together with the answer."""

    __tablename__ = "answer_finding"
    __table_args__ = (UniqueConstraint("answer_id", "research_doc_id", name="uq_answer_finding"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    answer_id: Mapped[int] = mapped_column(ForeignKey("answer.id", ondelete="CASCADE"), index=True)
    research_doc_id: Mapped[int] = mapped_column(ForeignKey("research_doc.id", ondelete="CASCADE"))
    finding: Mapped[str] = mapped_column(Text)


def database_url_from_env() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def make_engine(database_url: str) -> Engine:
    # Lazy: creating the engine does not connect, so importing the app needs no database.
    # hide_parameters: a failed statement's error never shows its parameters, which can hold user
    # text. The logs and the error responses then carry the SQL only.
    return create_engine(database_url, pool_pre_ping=True, hide_parameters=True)


# Autogenerate looks at the knowledge schema only (see wingmate_common.migrations).
include_in_autogenerate = autogenerate_filter(SCHEMA)
