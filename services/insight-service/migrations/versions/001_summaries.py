"""The insight schema: part summaries, week tasks and week summaries.

Revision ID: 001_summaries
Revises:
Create Date: 2026-12-07

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# Revision identifiers, used by Alembic. Migrations are frozen: never import app code here.
revision: str = "001_summaries"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "insight"


def upgrade() -> None:
    op.create_table(
        "part_summary",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("part_id", sa.Uuid(), nullable=False),
        sa.Column("week_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("topics", sa.Text(), nullable=False),
        sa.Column("feelings", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("helped_cards", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("not_helped_cards", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("user_tips", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("skipped_llm", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("part_id", name="uq_part_summary_part_id"),
        schema=SCHEMA,
    )
    op.create_index("ix_part_summary_week_id", "part_summary", ["week_id"], schema=SCHEMA)
    op.create_index("ix_part_summary_user_id", "part_summary", ["user_id"], schema=SCHEMA)

    op.create_table(
        "week_task",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("week_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("week_id", name="uq_week_task_week_id"),
        sa.CheckConstraint("status IN ('open', 'done', 'skipped')", name="status_valid"),
        schema=SCHEMA,
    )
    op.create_index("ix_week_task_user_id", "week_task", ["user_id"], schema=SCHEMA)

    op.create_table(
        "week_summary",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("week_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("feelings", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("helped_cards", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("not_helped_cards", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("week_id", name="uq_week_summary_week_id"),
        schema=SCHEMA,
    )
    op.create_index("ix_week_summary_user_id", "week_summary", ["user_id"], schema=SCHEMA)


def downgrade() -> None:
    op.drop_index("ix_week_summary_user_id", table_name="week_summary", schema=SCHEMA)
    op.drop_table("week_summary", schema=SCHEMA)
    op.drop_index("ix_week_task_user_id", table_name="week_task", schema=SCHEMA)
    op.drop_table("week_task", schema=SCHEMA)
    op.drop_index("ix_part_summary_user_id", table_name="part_summary", schema=SCHEMA)
    op.drop_index("ix_part_summary_week_id", table_name="part_summary", schema=SCHEMA)
    op.drop_table("part_summary", schema=SCHEMA)
