"""One rule for minutes: /budget, /journey and the week list count the same seconds the same way.

minutes_left = the seconds left in the week's budget, rounded down to whole minutes, never below 0.
minutes_used = 50 minus minutes_left. Synthetic data only (persona "Noa").
"""

from datetime import timedelta
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.budget import Budget, minutes_left_of, minutes_used_of
from app.insight_client import InsightJourney
from app.service import AccountService
from helpers import NOA_EMAIL, FakeClock, signup, start_part, use_up_the_budget


WEEK_LIST = "/history/weeks"


def _noa(db: Session, clock: FakeClock):
    return AccountService(db, clock).find_by_email(NOA_EMAIL)


@pytest.mark.parametrize(
    ("seconds_used", "minutes_left", "minutes_used"),
    [
        (0, 50, 0),  # nothing used
        (40, 49, 1),  # 2960 seconds left: 49 whole minutes, so 1 is counted as used
        (61, 48, 2),  # 2939 seconds left: 48 whole minutes and 59 seconds, so 2 are used
        (3000, 0, 50),  # fully used
        (3300, 0, 50),  # past the budget: never below zero
    ],
)
def test_the_one_rule_gives_minutes_left_and_used_from_the_same_seconds(
    seconds_used: int, minutes_left: int, minutes_used: int
):
    assert minutes_left_of(seconds_used) == minutes_left
    assert minutes_used_of(seconds_used) == minutes_used


@pytest.mark.parametrize(
    ("gap_seconds", "minutes_left", "minutes_used"),
    [(0, 50, 0), (40, 49, 1), (61, 48, 2)],
)
def test_budget_journey_and_the_week_list_show_the_same_minutes(
    client: TestClient,
    budget: Budget,
    clock: FakeClock,
    db: Session,
    insight: Mock,
    gap_seconds: int,
    minutes_left: int,
    minutes_used: int,
):
    signup(client)
    part, _ = budget.start_or_get_part(_noa(db, clock))
    budget.record_message(part)  # the first message adds nothing
    clock.advance(timedelta(seconds=gap_seconds))
    budget.record_message(part)
    insight.journey.return_value = InsightJourney(weeks=[])

    budget_body = client.get("/budget").json()
    [journey_week] = client.get("/journey").json()
    [history_week] = client.get(WEEK_LIST).json()

    assert budget_body["minutes_left"] == minutes_left
    assert journey_week["minutes_used"] == minutes_used
    assert history_week["minutes_used"] == minutes_used


def test_a_fully_used_week_shows_no_minutes_left_and_all_fifty_used(
    client: TestClient, budget: Budget, clock: FakeClock, db: Session, insight: Mock
):
    signup(client)
    use_up_the_budget(budget, clock, _noa(db, clock))
    insight.journey.return_value = InsightJourney(weeks=[])

    budget_body = client.get("/budget").json()
    [journey_week] = client.get("/journey").json()
    [history_week] = client.get(WEEK_LIST).json()

    assert budget_body["minutes_left"] == 0
    assert journey_week["minutes_used"] == 50
    assert history_week["minutes_used"] == 50


def test_a_past_week_is_counted_by_the_same_rule_after_the_reset(
    client: TestClient, budget: Budget, clock: FakeClock, db: Session
):
    signup(client)
    part, _ = budget.start_or_get_part(_noa(db, clock))
    budget.record_message(part)
    clock.advance(timedelta(seconds=40))
    budget.record_message(part)

    # The session token lasts 7 days from sign-in, so this stays just inside it (see test_history).
    clock.advance(timedelta(days=6, hours=23))
    start_part(client)

    weeks = client.get(WEEK_LIST).json()
    assert [week["minutes_used"] for week in weeks] == [0, 1]
