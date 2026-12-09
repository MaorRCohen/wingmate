"""The progress email's consent: user.progress_email_consent_at.

Set when the user asks for a progress email (POST /me/progress-email). The address is given to
insight-service only from this moment on, and the talk weeks counted at this moment are the ones the
next email is measured from (app.progress). NULL until the first request.

Written with IF NOT EXISTS, like 002 to 005: a column that is already there is left as it is. A
downgrade drops the column, so every consent time is lost; that is the only thing a downgrade loses.

Revision ID: 006_progress_email_consent
Revises: 005_display_name_and_onboarding
Create Date: 2026-12-09

"""

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic. Migrations are frozen: never import app code here.
revision: str = "006_progress_email_consent"
down_revision: str | None = "005_display_name_and_onboarding"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "session"


def upgrade() -> None:
    op.execute(
        f'ALTER TABLE {SCHEMA}."user" ADD COLUMN IF NOT EXISTS '
        "progress_email_consent_at timestamp with time zone"
    )


def downgrade() -> None:
    op.execute(f'ALTER TABLE {SCHEMA}."user" DROP COLUMN IF EXISTS progress_email_consent_at')
