"""Every database engine hides its statement parameters, so a failed statement never logs or returns
user text. Synthetic values only."""

from app.db import make_engine
from wingmate_common.migrations import make_engine as make_migration_engine

SYNTHETIC_URL = "postgresql+psycopg://wingmate_test:wingmate_test@localhost:5432/wingmate_test"


def test_the_session_service_engine_hides_statement_parameters():
    assert make_engine(SYNTHETIC_URL).hide_parameters is True


def test_the_shared_migration_engine_hides_statement_parameters():
    assert make_migration_engine(SYNTHETIC_URL).hide_parameters is True
