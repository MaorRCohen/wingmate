"""The user's own report of the week's task: week_task.user_report.

Revision ID: 003_week_task_report
Revises: 002_deleted_user
Create Date: 2026-12-08

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic. Migrations are frozen: never import app code here.
revision: str = "003_week_task_report"
down_revision: str | None = "002_deleted_user"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "insight"


def upgrade() -> None:
    op.add_column("week_task", sa.Column("user_report", sa.Text(), nullable=True), schema=SCHEMA)


def downgrade() -> None:
    op.drop_column("week_task", "user_report", schema=SCHEMA)
