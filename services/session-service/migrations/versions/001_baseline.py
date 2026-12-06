"""Baseline: the session schema as main creates it, before the 10-minute notice and the demo flag.

The EC2 server's session schema was made by main's create_all, with no version table.
app/migrate.py stamps that schema at this revision: it is not re-created. Frozen: later changes go
in new revisions.
The LangGraph tables (checkpointer, memory store) are not here: LangGraph creates them itself.

Revision ID: 001_baseline
Revises:
Create Date: 2026-12-06

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic. Migrations are frozen: never import app code here.
revision: str = "001_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "session"


def upgrade() -> None:
    # The pgvector type lives in public, where the memory store looks for it.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector SCHEMA public")

    op.create_table(
        "user",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("birth_year", sa.Integer(), nullable=False),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("terms_version", sa.String(32), nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleting_at", sa.DateTime(timezone=True), nullable=True),
        schema=SCHEMA,
    )

    op.create_table(
        "week",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey(f"{SCHEMA}.user.id"), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("seconds_used", sa.Integer(), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "starts_on"),
        schema=SCHEMA,
    )
    op.create_index("ix_session_week_user_id", "week", ["user_id"], schema=SCHEMA)

    op.create_table(
        "part",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("week_id", sa.Uuid(), sa.ForeignKey(f"{SCHEMA}.week.id"), nullable=False),
        sa.Column("langgraph_thread_id", sa.String(64), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("seconds", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("crisis_since", sa.DateTime(timezone=True), nullable=True),
        sa.Column("careful_mode", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.CheckConstraint("status IN ('active', 'paused', 'closed')", name="part_status"),
        schema=SCHEMA,
    )
    op.create_index("ix_session_part_week_id", "part", ["week_id"], schema=SCHEMA)

    op.create_table(
        "risk_alert",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey(f"{SCHEMA}.user.id"), nullable=False),
        sa.Column("part_id", sa.Uuid(), sa.ForeignKey(f"{SCHEMA}.part.id"), nullable=False),
        sa.Column("level", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "level IN ('none', 'history', 'current', 'imminent', 'unclassified')",
            name="risk_alert_level",
        ),
        schema=SCHEMA,
    )
    op.create_index("ix_session_risk_alert_user_id", "risk_alert", ["user_id"], schema=SCHEMA)
    op.create_index("ix_session_risk_alert_part_id", "risk_alert", ["part_id"], schema=SCHEMA)

    op.create_table(
        "citation",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("part_id", sa.Uuid(), sa.ForeignKey(f"{SCHEMA}.part.id"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("research_doc_id", sa.Integer(), nullable=True),
        sa.Column("memory_key", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('research', 'memory', 'web')", name="citation_kind"),
        schema=SCHEMA,
    )
    op.create_index("ix_session_citation_part_id", "citation", ["part_id"], schema=SCHEMA)


def downgrade() -> None:
    # Children before parents. The pgvector extension stays: other services may use it.
    op.drop_index("ix_session_citation_part_id", table_name="citation", schema=SCHEMA)
    op.drop_table("citation", schema=SCHEMA)
    op.drop_index("ix_session_risk_alert_part_id", table_name="risk_alert", schema=SCHEMA)
    op.drop_index("ix_session_risk_alert_user_id", table_name="risk_alert", schema=SCHEMA)
    op.drop_table("risk_alert", schema=SCHEMA)
    op.drop_index("ix_session_part_week_id", table_name="part", schema=SCHEMA)
    op.drop_table("part", schema=SCHEMA)
    op.drop_index("ix_session_week_user_id", table_name="week", schema=SCHEMA)
    op.drop_table("week", schema=SCHEMA)
    op.drop_table("user", schema=SCHEMA)
