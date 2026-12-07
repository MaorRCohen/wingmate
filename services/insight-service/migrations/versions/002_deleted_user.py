"""The delete tombstone: deleted_user, one row per user whose account was deleted.

Revision ID: 002_deleted_user
Revises: 001_summaries
Create Date: 2026-12-08

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic. Migrations are frozen: never import app code here.
revision: str = "002_deleted_user"
down_revision: str | None = "001_summaries"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "insight"


def upgrade() -> None:
    op.create_table(
        "deleted_user",
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=False),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_table("deleted_user", schema=SCHEMA)
