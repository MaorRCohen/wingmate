"""A week runs 7 days from 00:00 in WEEK_TIMEZONE on the weekday the user signed up.

Noa signed up on Thursday 2026-12-03, which is 14:00 in Israel. Times below are Israel wall-clock.
"""

from datetime import UTC, date, datetime

from app.budget import week_window
from helpers import ISRAEL, NOW, israel


def test_the_week_starts_at_midnight_on_the_signup_weekday():
    window = week_window(signed_up_at=NOW, now=israel(2026, 12, 3, 14, 0), zone=ISRAEL)

    assert window.starts_on == date(2026, 12, 3)
    assert window.next_reset_at == israel(2026, 12, 10)


def test_the_reset_day_is_the_weekday_in_israel_not_in_utc():
    # Thursday 22:30 UTC is already Friday 00:30 in Israel, so this user's weeks reset on Fridays.
    signed_up_at = datetime(2026, 12, 3, 22, 30, tzinfo=UTC)

    window = week_window(signed_up_at=signed_up_at, now=israel(2026, 12, 4, 9, 0), zone=ISRAEL)

    assert window.starts_on == date(2026, 12, 4)
    assert window.next_reset_at == israel(2026, 12, 11)


def test_wednesday_2359_is_still_the_old_week():
    window = week_window(signed_up_at=NOW, now=israel(2026, 12, 9, 23, 59), zone=ISRAEL)

    assert window.starts_on == date(2026, 12, 3)
    assert window.next_reset_at == israel(2026, 12, 10)


def test_thursday_0001_starts_the_next_week():
    window = week_window(signed_up_at=NOW, now=israel(2026, 12, 10, 0, 1), zone=ISRAEL)

    assert window.starts_on == date(2026, 12, 10)
    assert window.next_reset_at == israel(2026, 12, 17)


def test_thursday_midnight_exactly_starts_the_next_week():
    window = week_window(signed_up_at=NOW, now=israel(2026, 12, 10, 0, 0), zone=ISRAEL)

    assert window.starts_on == date(2026, 12, 10)
