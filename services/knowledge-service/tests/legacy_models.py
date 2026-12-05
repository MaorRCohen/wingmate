"""Frozen copy of main's app/db.py models, from before the research library. Tests only.

The EC2 server's knowledge schema was made by main's create_all, with no version table. These
models build that same schema, so the migration tests start from what the server really has.
Do not update this file: it is a snapshot. Schema changes go in migrations/versions/.
"""

from __future__ import annotations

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
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.embeddings import EMBEDDING_DIM

SCHEMA = "knowledge"


def utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA)


class Question(Base):
    __tablename__ = "question"
    __table_args__ = (CheckConstraint("depth IN ('short', 'deeper')", name="depth_valid"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order: Mapped[int] = mapped_column(Integer, unique=True)
    text: Mapped[str] = mapped_column(Text)
    depth: Mapped[str] = mapped_column(String(16))
    is_required: Mapped[bool] = mapped_column(Boolean)


class Answer(Base):
    __tablename__ = "answer"
    __table_args__ = (UniqueConstraint("user_id", "question_id", name="uq_answer_user_question"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question.id"))
    text: Mapped[str] = mapped_column(Text)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ResearchDoc(Base):
    """One row per research chunk. chunk_text is what gets embedded and cited."""

    __tablename__ = "research_doc"
    __table_args__ = (
        Index(
            "ix_research_doc_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    publisher: Mapped[str] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_level: Mapped[str] = mapped_column(String(64))
    topic: Mapped[str] = mapped_column(String(64))
    chunk_text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))


class AnswerFinding(Base):
    """The research chunks mapped to one answer. Deleted together with the answer."""

    __tablename__ = "answer_finding"
    __table_args__ = (UniqueConstraint("answer_id", "research_doc_id", name="uq_answer_finding"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    answer_id: Mapped[int] = mapped_column(ForeignKey("answer.id", ondelete="CASCADE"), index=True)
    research_doc_id: Mapped[int] = mapped_column(ForeignKey("research_doc.id", ondelete="CASCADE"))
    finding: Mapped[str] = mapped_column(Text)
