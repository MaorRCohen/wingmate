"""What a safety outcome changes in the database, and the crisis rules for the budget.

While a part is in crisis, recorded messages add 0 seconds. Only a check-in clears the crisis.
Risk alerts keep a level and a time, never the message text.
"""

from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.budget import Budget
from app.db import RiskAlert
from app.safety.classifier import Level
from app.safety.crisis import CrisisService
from app.safety.decision import assess
from app.settings import Settings
from fakes import FakeClassifier
from helpers import FakeClock


@pytest.fixture
def crisis(db: Session, clock: FakeClock, settings: Settings, budget: Budget) -> CrisisService:
    return CrisisService(db, clock, settings, budget)


def _current_level_assessment():
    return assess(
        "Noa writes something", [], careful_mode=False, classifier=FakeClassifier(Level.CURRENT)
    )


def test_time_spent_in_crisis_is_not_counted(budget, clock, noa, crisis):
    part, _ = budget.start_or_get_part(noa)
    budget.record_message(part)  # the first message adds nothing
    clock.advance(timedelta(minutes=1))
    budget.record_message(part)  # one minute, counted
    crisis.record_outcome(noa, part, _current_level_assessment())

    clock.advance(timedelta(minutes=3))
    budget.record_message(part)  # in crisis: adds nothing
    clock.advance(timedelta(minutes=3))
    budget.record_message(part)  # still in crisis: adds nothing

    assert budget.status(noa).minutes_left == 49


def test_time_before_a_check_in_is_not_counted_after_it(budget, clock, noa, crisis):
    part, _ = budget.start_or_get_part(noa)
    budget.record_message(part)
    crisis.record_outcome(noa, part, _current_level_assessment())
    clock.advance(timedelta(minutes=20))
    crisis.check_in(noa, part.id, score=8)  # clears the crisis

    clock.advance(timedelta(minutes=1))
    budget.record_message(part)  # counts from the check-in: one minute, not the 3-minute cap

    assert budget.status(noa).minutes_left == 49


@pytest.mark.parametrize(
    ("message", "level", "error", "careful_mode", "alert_levels", "in_crisis"),
    [
        ("Noa writes", Level.CURRENT, None, False, ["current"], True),
        ("Noa writes", Level.IMMINENT, None, False, ["imminent"], True),
        ("Noa writes", Level.HISTORY, None, False, ["history"], False),
        ("Noa writes", Level.NONE, None, False, [], False),
        ("k!ll mys3lf", None, TimeoutError(), False, ["unclassified"], True),
        ("Noa writes", None, TimeoutError(), False, [], False),
        ("k!ll mys3lf", Level.NONE, None, True, ["none"], True),
        ("k!ll mys3lf", Level.NONE, None, False, [], False),
    ],
)
def test_each_outcome_writes_the_right_alerts_and_crisis(
    budget, noa, crisis, db, message, level, error, careful_mode, alert_levels, in_crisis
):
    part, _ = budget.start_or_get_part(noa)
    assessment = assess(
        message,
        [],
        careful_mode=careful_mode,
        classifier=FakeClassifier(level=level, error=error),
    )

    crisis.record_outcome(noa, part, assessment)

    written = db.scalars(select(RiskAlert.level).where(RiskAlert.part_id == part.id)).all()
    assert sorted(written) == sorted(alert_levels)
    assert (part.crisis_since is not None) is in_crisis


def test_a_risk_alert_has_no_text_column():
    columns = {column.name for column in RiskAlert.__table__.columns}

    assert columns == {"id", "user_id", "part_id", "level", "created_at"}
