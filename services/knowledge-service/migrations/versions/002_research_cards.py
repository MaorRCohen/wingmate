"""Research library cards: the card columns, the types index, and the placeholder docs removed.

main seeded three placeholder research docs (evidence_level 'placeholder'). They are deleted here,
with their answer findings. Saved answers stay. The cards themselves are loaded by the app at
startup (app/research_library.py), not here.

The placeholders are deleted before the columns change, so no row needs a value for a new column.
A downgrade restores the columns and the String(64) types, not the placeholder rows or findings.

Revision ID: 002_research_cards
Revises: 001_baseline
Create Date: 2026-12-05

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# Revision identifiers, used by Alembic. Migrations are frozen: never import app code here.
revision: str = "002_research_cards"
down_revision: str | None = "001_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "knowledge"
TABLE = "research_doc"

CARD_COLUMNS: list[tuple[str, sa.types.TypeEngine]] = [
    ("kind", sa.String(32)),
    ("sources", postgresql.JSONB()),
    ("read", sa.String(16)),
    ("license", sa.String(32)),
    ("finding", sa.Text()),
    ("agent_can_offer", sa.Text()),
    ("tags", sa.ARRAY(sa.Text())),
    ("evidence", sa.Text()),
    ("study_design", sa.String(32)),
    ("sample_size", sa.Integer()),
    ("n_studies", sa.Integer()),
    ("types", sa.ARRAY(sa.Text())),
    ("mention_to_user", sa.Text()),
]


def upgrade() -> None:
    # Answer findings first, then the docs. Saved answers are not touched.
    op.execute(
        f"DELETE FROM {SCHEMA}.answer_finding WHERE research_doc_id IN "
        f"(SELECT id FROM {SCHEMA}.{TABLE} WHERE evidence_level = 'placeholder')"
    )
    op.execute(f"DELETE FROM {SCHEMA}.{TABLE} WHERE evidence_level = 'placeholder'")

    op.add_column(TABLE, sa.Column("card_id", sa.Integer(), nullable=True), schema=SCHEMA)
    op.create_unique_constraint(
        "research_doc_card_id_key", TABLE, ["card_id"], schema=SCHEMA
    )
    for name, column_type in CARD_COLUMNS:
        op.add_column(TABLE, sa.Column(name, column_type, nullable=True), schema=SCHEMA)

    # The model now declares both as Text (evidence_level holds high/medium/low, topic a tag).
    op.alter_column(
        TABLE,
        "evidence_level",
        existing_type=sa.String(64),
        type_=sa.Text(),
        schema=SCHEMA,
    )
    op.alter_column(TABLE, "topic", existing_type=sa.String(64), type_=sa.Text(), schema=SCHEMA)

    op.create_index(
        "ix_research_doc_types", TABLE, ["types"], schema=SCHEMA, postgresql_using="gin"
    )


def downgrade() -> None:
    op.drop_index("ix_research_doc_types", table_name=TABLE, schema=SCHEMA)
    for name, _ in reversed(CARD_COLUMNS):
        op.drop_column(TABLE, name, schema=SCHEMA)
    op.drop_constraint("research_doc_card_id_key", TABLE, type_="unique", schema=SCHEMA)
    op.drop_column(TABLE, "card_id", schema=SCHEMA)
    op.alter_column(TABLE, "topic", existing_type=sa.Text(), type_=sa.String(64), schema=SCHEMA)
    op.alter_column(
        TABLE,
        "evidence_level",
        existing_type=sa.Text(),
        type_=sa.String(64),
        schema=SCHEMA,
    )
