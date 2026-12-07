"""The real Hebrew questionnaire: 99 questions in three address forms, the first 5 required.

The 15 English placeholders (seed_data.py, removed in this revision) are deleted, with every answer
to them and each answer's research findings. Every question and answer in the table is one of
these: the seed only ever filled an empty question table. On the server they are synthetic test
data only. Saved answers are not kept here, unlike 002: these answers are to the placeholders.

Then the 99 questions are loaded from app/questions_he.json. The file is read when this revision
runs, so it is the only data a revision reads from outside itself. Later wording changes go in a new
revision, never by editing this file or the data it reads.

The columns: text (the masculine form) is renamed text_m, and text_f and text_p are added, plus
source_no. is_required is true for order 1 to 5 only, a fixed rule of this revision.

A downgrade keeps the 99 questions and every answer, and restores the single text column (the
masculine form). It does not restore the placeholders: their text is not in the repository any more.
Upgrading again after a downgrade deletes the answers made since, as the first run deleted the
placeholder answers: they are answers to these questions.

Revision ID: 004_questionnaire_he
Revises: 003_card_phrasing
Create Date: 2026-12-07

"""

import json
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic. Migrations are frozen: never import app code here.
revision: str = "004_questionnaire_he"
down_revision: str | None = "003_card_phrasing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "knowledge"
# migrations/versions/this file -> migrations -> the service root, which holds app/.
QUESTIONS_FILE = Path(__file__).resolve().parents[2] / "app" / "questions_he.json"
REQUIRED_ORDERS = 5  # is_required for order 1 to 5, as this revision decides


def upgrade() -> None:
    # The findings of every answer first, then the answers, then the placeholder questions.
    op.execute(
        f"DELETE FROM {SCHEMA}.answer_finding WHERE answer_id IN (SELECT id FROM {SCHEMA}.answer)"
    )
    op.execute(f"DELETE FROM {SCHEMA}.answer")
    op.execute(f"DELETE FROM {SCHEMA}.question")

    op.alter_column(
        "question", "text", new_column_name="text_m", existing_type=sa.Text(), schema=SCHEMA
    )
    # The table is empty now, so the new NOT NULL columns need no default.
    op.add_column("question", sa.Column("text_f", sa.Text(), nullable=False), schema=SCHEMA)
    op.add_column("question", sa.Column("text_p", sa.Text(), nullable=False), schema=SCHEMA)
    op.add_column("question", sa.Column("source_no", sa.Integer(), nullable=False), schema=SCHEMA)

    questions = sa.table(
        "question",
        sa.column("order", sa.Integer),
        sa.column("text_m", sa.Text),
        sa.column("text_f", sa.Text),
        sa.column("text_p", sa.Text),
        sa.column("depth", sa.String),
        sa.column("is_required", sa.Boolean),
        sa.column("source_no", sa.Integer),
        schema=SCHEMA,
    )
    rows = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    op.bulk_insert(
        questions,
        [
            {
                "order": row["order"],
                "text_m": row["text_m"],
                "text_f": row["text_f"],
                "text_p": row["text_p"],
                "depth": row["depth"],
                "is_required": row["order"] <= REQUIRED_ORDERS,
                "source_no": row["source_no"],
            }
            for row in rows
        ],
    )


def downgrade() -> None:
    op.drop_column("question", "source_no", schema=SCHEMA)
    op.drop_column("question", "text_p", schema=SCHEMA)
    op.drop_column("question", "text_f", schema=SCHEMA)
    op.alter_column(
        "question", "text_m", new_column_name="text", existing_type=sa.Text(), schema=SCHEMA
    )
