"""Baseline: the knowledge schema as main creates it (before the research library).

Servers that already have this schema from main's create_all are stamped at this revision by
app/migrate.py. They are not re-created. Frozen: later changes go in new revisions.

Revision ID: 001_baseline
Revises:
Create Date: 2026-12-05

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

# Revision identifiers, used by Alembic. Migrations are frozen: never import app code here.
revision: str = "001_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "knowledge"
EMBEDDING_DIM = 1024  # Titan Text Embeddings V2, as on main


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "question",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order", sa.Integer(), nullable=False, unique=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("depth", sa.String(16), nullable=False),
        sa.Column("is_required", sa.Boolean(), nullable=False),
        sa.CheckConstraint("depth IN ('short', 'deeper')", name="depth_valid"),
        schema=SCHEMA,
    )

    op.create_table(
        "answer",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column(
            "question_id", sa.Integer(), sa.ForeignKey(f"{SCHEMA}.question.id"), nullable=False
        ),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "question_id", name="uq_answer_user_question"),
        schema=SCHEMA,
    )
    op.create_index("ix_knowledge_answer_user_id", "answer", ["user_id"], schema=SCHEMA)

    op.create_table(
        "research_doc",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("publisher", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("evidence_level", sa.String(64), nullable=False),
        sa.Column("topic", sa.String(64), nullable=False),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(EMBEDDING_DIM), nullable=False),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_research_doc_embedding_hnsw",
        "research_doc",
        ["embedding"],
        schema=SCHEMA,
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "answer_finding",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "answer_id",
            sa.Integer(),
            sa.ForeignKey(f"{SCHEMA}.answer.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "research_doc_id",
            sa.Integer(),
            sa.ForeignKey(f"{SCHEMA}.research_doc.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("finding", sa.Text(), nullable=False),
        sa.UniqueConstraint("answer_id", "research_doc_id", name="uq_answer_finding"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_knowledge_answer_finding_answer_id", "answer_finding", ["answer_id"], schema=SCHEMA
    )


def downgrade() -> None:
    # The schema itself and the version table stay: Alembic records the downgrade in that table.
    op.drop_table("answer_finding", schema=SCHEMA)
    op.drop_table("research_doc", schema=SCHEMA)
    op.drop_table("answer", schema=SCHEMA)
    op.drop_table("question", schema=SCHEMA)
