"""The weekly 50-minute budget, tested on the service: fake clock, mocked insight-service."""

from datetime import timedelta
from unittest.mock import Mock

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.budget import Budget, PartNotActive, PartNotFound, WeekExhausted
from app.db import Part, Week
from helpers import FakeClock, israel, use_up_the_budget


def test_gaps_between_messages_add_up(budget: Budget, clock: FakeClock, noa):
    part, _ = budget.start_or_get_part(noa)
    budget.record_message(part)  # the first message of a part adds nothing
    clock.advance(timedelta(minutes=1))
    budget.record_message(part)
    clock.advance(timedelta(minutes=2))
    budget.record_message(part)

    assert budget.status(noa).minutes_left == 47


def test_a_two_hour_gap_counts_as_three_minutes(budget: Budget, clock: FakeClock, noa):
    part, _ = budget.start_or_get_part(noa)
    budget.record_message(part)
    clock.advance(timedelta(hours=2))
    budget.record_message(part)

    assert budget.status(noa).minutes_left == 47


def test_the_first_message_of_a_part_adds_nothing(
    budget: Budget, clock: FakeClock, noa, db: Session
):
    part, _ = budget.start_or_get_part(noa)
    clock.advance(timedelta(minutes=10))  # time before the first message is not counted
    budget.record_message(part)

    assert db.get(Part, part.id).seconds == 0
    assert budget.status(noa).minutes_left == 50


def test_a_clock_that_moves_backwards_adds_nothing(budget: Budget, clock: FakeClock, noa):
    part, _ = budget.start_or_get_part(noa)
    budget.record_message(part)
    clock.advance(timedelta(minutes=-5))
    budget.record_message(part)

    assert budget.status(noa).minutes_left == 50


def test_minutes_left_are_rounded_down(budget: Budget, clock: FakeClock, noa):
    part, _ = budget.start_or_get_part(noa)
    budget.record_message(part)
    clock.advance(timedelta(seconds=90))
    budget.record_message(part)

    # 90 seconds used leaves 2910 seconds: 48 whole minutes and 30 seconds.
    assert budget.status(noa).minutes_left == 48


def test_reaching_fifty_minutes_closes_the_week_and_the_part(
    budget: Budget, clock: FakeClock, noa, db: Session
):
    part, _ = budget.start_or_get_part(noa)
    budget.record_message(part)
    for _ in range(16):
        clock.advance(timedelta(minutes=3))
        assert budget.record_message(part) is False  # 48 minutes used so far
    clock.advance(timedelta(minutes=3))
    assert budget.record_message(part) is True  # only 2 of these 3 minutes fit in the budget

    status = budget.status(noa)
    assert status.week_closed is True
    assert status.minutes_left == 0
    assert status.active_part is None
    assert db.get(Part, part.id).status == "closed"
    assert db.get(Part, part.id).seconds == 50 * 60
    assert db.scalar(select(Week)).closed_at == clock()


def test_a_used_up_week_refuses_a_new_part_with_the_next_reset(
    budget: Budget, clock: FakeClock, noa
):
    use_up_the_budget(budget, clock, noa)

    with pytest.raises(WeekExhausted) as refused:
        budget.start_or_get_part(noa)

    assert refused.value.next_reset_at == israel(2026, 12, 10)


def test_the_budget_refills_at_thursday_midnight_in_israel(
    budget: Budget, clock: FakeClock, noa
):
    use_up_the_budget(budget, clock, noa)

    clock.set_to(israel(2026, 12, 10, 0, 0))
    status = budget.status(noa)
    assert status.minutes_left == 50
    assert status.week_closed is False

    part, created = budget.start_or_get_part(noa)
    assert created is True
    assert part.status == "active"


def test_wednesday_2359_is_still_used_up_and_thursday_0001_is_fresh(
    budget: Budget, clock: FakeClock, noa
):
    use_up_the_budget(budget, clock, noa)

    clock.set_to(israel(2026, 12, 9, 23, 59))
    with pytest.raises(WeekExhausted):
        budget.start_or_get_part(noa)

    clock.set_to(israel(2026, 12, 10, 0, 1))
    assert budget.status(noa).minutes_left == 50


def test_one_week_row_is_kept_however_often_the_week_is_read(
    budget: Budget, noa, db: Session
):
    budget.status(noa)
    budget.status(noa)
    budget.start_or_get_part(noa)

    assert len(db.scalars(select(Week)).all()) == 1


def test_pause_marks_the_part_paused_and_tells_insight_once(
    budget: Budget, clock: FakeClock, noa, insight: Mock
):
    part, _ = budget.start_or_get_part(noa)
    budget.record_message(part)
    clock.advance(timedelta(minutes=1))
    budget.record_message(part)

    paused = budget.pause(noa, part.id)

    assert paused.status == "paused"
    assert paused.ended_at == clock()
    insight.part_paused.assert_called_once_with(
        user_id=noa.id, part_id=part.id, week_id=part.week_id
    )


def test_pausing_twice_tells_insight_only_once(budget: Budget, noa, insight: Mock):
    part, _ = budget.start_or_get_part(noa)
    budget.pause(noa, part.id)

    assert budget.pause(noa, part.id).status == "paused"
    assert insight.part_paused.call_count == 1


def test_insight_being_down_does_not_fail_the_pause(
    budget: Budget, noa, insight: Mock, db: Session
):
    insight.part_paused.side_effect = httpx.ConnectError("insight-service is down")
    part, _ = budget.start_or_get_part(noa)

    paused = budget.pause(noa, part.id)

    assert paused.status == "paused"
    assert db.get(Part, part.id).status == "paused"  # saved before insight was called


def test_another_users_part_is_not_found(budget: Budget, noa, noa_second):
    part, _ = budget.start_or_get_part(noa)

    with pytest.raises(PartNotFound):
        budget.pause(noa_second, part.id)


def test_a_closed_part_cannot_be_paused(budget: Budget, clock: FakeClock, noa):
    part = use_up_the_budget(budget, clock, noa)

    with pytest.raises(PartNotActive):
        budget.pause(noa, part.id)


def test_a_closed_part_refuses_messages(budget: Budget, clock: FakeClock, noa):
    part = use_up_the_budget(budget, clock, noa)

    with pytest.raises(PartNotActive):
        budget.record_message(part)
