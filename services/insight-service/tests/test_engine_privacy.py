"""The database engine hides its statement parameters, so a failed statement never logs or returns
user text. Synthetic values only."""

from app.db import make_engine

SYNTHETIC_URL = "postgresql+psycopg://wingmate_test:wingmate_test@localhost:5432/wingmate_test"


def test_the_engine_hides_statement_parameters():
    assert make_engine(SYNTHETIC_URL).hide_parameters is True
