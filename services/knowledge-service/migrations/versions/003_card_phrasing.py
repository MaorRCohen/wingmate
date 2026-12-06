"""Cohere embeddings with phrasings: card_phrasing, and the model name next to each vector.

The vectors change model (Titan to Cohere Embed multilingual v3). Existing research_doc rows get
embed_model NULL, which search ignores. Until the loader runs, the library is not searched at all:
a failed embedding at startup means no research sources, never a mix of two models. The loader
embeds every card again at startup and fills embed_model.

card_phrasing has no vector index: the library is a few dozen cards with a few phrasings each, so a
scan is cheap.

Revision ID: 003_card_phrasing
Revises: 002_research_cards
Create Date: 2026-12-06

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

# Revision identifiers, used by Alembic. Migrations are frozen: never import app code here.
revision: str = "003_card_phrasing"
down_revision: str | None = "002_research_cards"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "knowledge"
EMBEDDING_DIM = 1024  # Cohere Embed multilingual v3


def upgrade() -> None:
    op.add_column(
        "research_doc", sa.Column("embed_model", sa.Text(), nullable=True), schema=SCHEMA
    )
    op.create_table(
        "card_phrasing",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "card_id",
            sa.Integer(),
            sa.ForeignKey(f"{SCHEMA}.research_doc.card_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(EMBEDDING_DIM), nullable=False),
        sa.Column("embed_model", sa.Text(), nullable=True),
        sa.UniqueConstraint("card_id", "text", name="uq_card_phrasing_card_text"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_knowledge_card_phrasing_card_id", "card_phrasing", ["card_id"], schema=SCHEMA
    )


def downgrade() -> None:
    op.drop_index("ix_knowledge_card_phrasing_card_id", table_name="card_phrasing", schema=SCHEMA)
    op.drop_table("card_phrasing", schema=SCHEMA)
    op.drop_column("research_doc", "embed_model", schema=SCHEMA)
