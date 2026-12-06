"""An older session database gets the new columns when the service starts, and keeps its rows.
Synthetic persona "Noa" only."""

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.db import SCHEMA, create_schema
from helpers import NOA_EMAIL


def test_an_older_database_gets_the_new_columns_on_start_and_keeps_its_rows(engine: Engine):
    create_schema(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                f'INSERT INTO {SCHEMA}."user" (id, email, password_hash, birth_year, consent_at, '
                "terms_version, created_at) VALUES (gen_random_uuid(), :email, 'synthetic-hash', "
                "1995, now(), 'synthetic-v1', now())"
            ),
            {"email": NOA_EMAIL},
        )
        # What an older server database has before this change.
        connection.execute(text(f'ALTER TABLE {SCHEMA}."user" DROP COLUMN is_premium'))
        connection.execute(text(f'ALTER TABLE {SCHEMA}."user" DROP COLUMN deleting_at'))
        connection.execute(text(f'ALTER TABLE {SCHEMA}."week" DROP COLUMN time_notice_shown'))

    create_schema(engine)  # the service starts again

    with engine.connect() as connection:
        row = connection.execute(
            text(f'SELECT email, is_premium, deleting_at FROM {SCHEMA}."user"')
        ).one()
        connection.execute(text(f"SELECT time_notice_shown FROM {SCHEMA}.week")).all()
    assert row.email == NOA_EMAIL
    assert row.is_premium is False
    assert row.deleting_at is None


def test_starting_twice_changes_nothing(engine: Engine):
    create_schema(engine)
    create_schema(engine)  # no error, no second column
    with engine.connect() as connection:
        count = connection.execute(
            text(
                "SELECT count(*) FROM information_schema.columns "
                "WHERE table_schema = :schema AND table_name = 'user' "
                "AND column_name = 'is_premium'"
            ),
            {"schema": SCHEMA},
        ).scalar_one()
    assert count == 1
