"""The reminder consent flag: user.reminder_consent, the reminder box at signup (never the Terms).

Written with IF NOT EXISTS, like 002: a column that is already there is left as it is. A downgrade
drops the column, so the consent of every row is lost; that is the only thing a downgrade loses.

Revision ID: 003_reminder_consent
Revises: 002_time_notice_and_premium
Create Date: 2026-12-07

"""

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic. Migrations are frozen: never import app code here.
revision: str = "003_reminder_consent"
down_revision: str | None = "002_time_notice_and_premium"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "session"


def upgrade() -> None:
    op.execute(
        f'ALTER TABLE {SCHEMA}."user" ADD COLUMN IF NOT EXISTS '
        "reminder_consent boolean NOT NULL DEFAULT false"
    )


def downgrade() -> None:
    op.execute(f'ALTER TABLE {SCHEMA}."user" DROP COLUMN IF EXISTS reminder_consent')
