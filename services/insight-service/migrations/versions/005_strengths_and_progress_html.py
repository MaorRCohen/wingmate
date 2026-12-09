"""Strengths of a part, and the HTML body of an email.

part_summary.strengths: the character strengths the model saw in the part, each as {"id", "how"}.
The id is from wingmate_common.strengths; "how" is internal only (never in an email, the app or
Langfuse). A row from before this revision starts with no strengths.

email_outbox.body_html: the HTML version of a progress email, NULL for a reminder (plain text only).

Revision ID: 005_strengths_and_progress_html
Revises: 004_email_outbox
Create Date: 2026-12-09

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# Revision identifiers, used by Alembic. Migrations are frozen: never import app code here.
revision: str = "005_strengths_and_progress_html"
down_revision: str | None = "004_email_outbox"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "insight"


def upgrade() -> None:
    op.add_column(
        "part_summary",
        sa.Column(
            "strengths",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        schema=SCHEMA,
    )
    op.add_column(
        "email_outbox",
        sa.Column("body_html", sa.Text(), nullable=True),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_column("email_outbox", "body_html", schema=SCHEMA)
    op.drop_column("part_summary", "strengths", schema=SCHEMA)
