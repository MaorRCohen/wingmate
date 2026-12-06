"""The demo Premium flag, and the 10-minute notice's once-a-week flag.

user.is_premium is a demo flag: there is no payment behind it. week.time_notice_shown records that
the 10-minute notice was shown this week. Both default to false, so existing rows keep their
meaning, and Postgres adds a constant default without rewriting the table.

Written with IF NOT EXISTS: a column that is already there is left as it is. A downgrade drops the
two columns, so the flags of the rows are lost; that is the only thing a downgrade loses here.

Revision ID: 002_time_notice_and_premium
Revises: 001_baseline
Create Date: 2026-12-06

"""

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic. Migrations are frozen: never import app code here.
revision: str = "002_time_notice_and_premium"
down_revision: str | None = "001_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "session"


def upgrade() -> None:
    op.execute(
        f'ALTER TABLE {SCHEMA}."user" ADD COLUMN IF NOT EXISTS '
        "is_premium boolean NOT NULL DEFAULT false"
    )
    op.execute(
        f"ALTER TABLE {SCHEMA}.week ADD COLUMN IF NOT EXISTS "
        "time_notice_shown boolean NOT NULL DEFAULT false"
    )


def downgrade() -> None:
    op.execute(f'ALTER TABLE {SCHEMA}."user" DROP COLUMN IF EXISTS is_premium')
    op.execute(f"ALTER TABLE {SCHEMA}.week DROP COLUMN IF EXISTS time_notice_shown")
