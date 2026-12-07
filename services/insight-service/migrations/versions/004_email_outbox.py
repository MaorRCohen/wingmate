"""The email outbox: one row per outgoing email the heartbeat decided on (reminders now, progress
later). No address is stored: it is read from session-service at send time.

Revision ID: 004_email_outbox
Revises: 003_week_task_report
Create Date: 2026-12-07

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic. Migrations are frozen: never import app code here.
revision: str = "004_email_outbox"
down_revision: str | None = "003_week_task_report"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "insight"


def upgrade() -> None:
    op.create_table(
        "email_outbox",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("period_key", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "user_id", "kind", "period_key", name="uq_email_outbox_user_kind_period"
        ),
        sa.CheckConstraint("kind IN ('reminder', 'progress')", name="kind_valid"),
        sa.CheckConstraint(
            "status IN ('pending', 'sent', 'failed', 'skipped')", name="status_valid"
        ),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_table("email_outbox", schema=SCHEMA)
