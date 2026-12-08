"""The first-run state: user.display_name (optional, 1 to 40 characters) and user.onboarding_done.

display_name is NULL until the user gives a name. onboarding_done is false until the tutorial is
finished or skipped; a row that existed before this revision starts at false, so its owner sees the
tutorial once.

Written with IF NOT EXISTS, like 002 to 004: a column that is already there is left as it is. A
downgrade drops both columns, so the names and the tutorial state of every row are lost; that is
the only thing a downgrade loses.

Revision ID: 005_display_name_and_onboarding
Revises: 004_ui_preferences
Create Date: 2026-12-08

"""

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic. Migrations are frozen: never import app code here.
revision: str = "005_display_name_and_onboarding"
down_revision: str | None = "004_ui_preferences"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "session"


def upgrade() -> None:
    op.execute(f'ALTER TABLE {SCHEMA}."user" ADD COLUMN IF NOT EXISTS display_name varchar(40)')
    op.execute(
        f'ALTER TABLE {SCHEMA}."user" ADD COLUMN IF NOT EXISTS '
        "onboarding_done boolean NOT NULL DEFAULT false"
    )


def downgrade() -> None:
    op.execute(f'ALTER TABLE {SCHEMA}."user" DROP COLUMN IF EXISTS display_name')
    op.execute(f'ALTER TABLE {SCHEMA}."user" DROP COLUMN IF EXISTS onboarding_done')
