"""The UI choices: user.address_form, user.theme and user.avatar, with the defaults for every row.

address_form is the form the persona uses in Hebrew: m (masculine), f (feminine) or p (plural, the
polite form, the default). theme is the world, avatar is the avatar. The values are checked by the
API (app.preferences), not by the database, as the other text columns are.

Written with IF NOT EXISTS, like 002 and 003: a column that is already there is left as it is. A
downgrade drops the three columns, so the choices of every row are lost; that is the only thing a
downgrade loses.

Revision ID: 004_ui_preferences
Revises: 003_reminder_consent
Create Date: 2026-12-07

"""

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic. Migrations are frozen: never import app code here.
revision: str = "004_ui_preferences"
down_revision: str | None = "003_reminder_consent"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "session"


def upgrade() -> None:
    op.execute(
        f'ALTER TABLE {SCHEMA}."user" ADD COLUMN IF NOT EXISTS '
        "address_form varchar(1) NOT NULL DEFAULT 'p'"
    )
    op.execute(
        f'ALTER TABLE {SCHEMA}."user" ADD COLUMN IF NOT EXISTS '
        "theme varchar(16) NOT NULL DEFAULT 'aurora'"
    )
    op.execute(
        f'ALTER TABLE {SCHEMA}."user" ADD COLUMN IF NOT EXISTS '
        "avatar varchar(16) NOT NULL DEFAULT 'orb'"
    )


def downgrade() -> None:
    op.execute(f'ALTER TABLE {SCHEMA}."user" DROP COLUMN IF EXISTS address_form')
    op.execute(f'ALTER TABLE {SCHEMA}."user" DROP COLUMN IF EXISTS theme')
    op.execute(f'ALTER TABLE {SCHEMA}."user" DROP COLUMN IF EXISTS avatar')
