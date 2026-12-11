"""The week-end message: the fixed text with the user's reset day, sent only when the budget closes
the week, and never after a distress protocol in the same part. Synthetic persona "Noa" only.
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.budget import reset_weekday
from app.safety.classifier import Level
from app.safety.texts import STOP_TEXT
from app.week_end import HEBREW_WEEKDAY, WEEK_END_TEMPLATE, week_end_message
from fakes import FakeClassifier
from helpers import FakeClock, check_in, israel, send, signup, start_part

ISRAEL = ZoneInfo("Asia/Jerusalem")


def send_until_the_week_closes(client: TestClient, clock: FakeClock, part_id: str) -> dict:
    """Sends messages 3 minutes apart until a reply closes the week. Returns that reply."""
    for _ in range(17):
        clock.advance(timedelta(minutes=3))
        body = send(client, part_id, "Still talking.").json()
        if body.get("week_closed"):
            return body
    raise AssertionError("the week never closed")


@pytest.mark.parametrize(
    ("weekday", "name"),
    [
        (0, "יום שני"),
        (1, "יום שלישי"),
        (2, "יום רביעי"),
        (3, "יום חמישי"),
        (4, "יום שישי"),
        (5, "יום שבת"),
        (6, "יום ראשון"),
    ],
)
def test_each_weekday_has_its_hebrew_name(weekday, name):
    assert HEBREW_WEEKDAY[weekday] == name


def test_the_week_end_text_is_exact_and_names_the_reset_day():
    assert week_end_message(6) == (
        "איזה כיף שטוב לך כאן 💙 הדקות החינמיות של השבוע הסתיימו. "
        "אם רוצים להמשיך כבר עכשיו, מנוי Premium פותח לך עוד זמן יחד. "
        "ואם לא, נתראה ביום ראשון."
    )
    assert WEEK_END_TEMPLATE.count("{reset_day}") == 1


def test_the_reset_weekday_is_read_in_the_week_timezone_not_utc():
    # Saturday 23:30 in UTC is already Sunday 01:30 in Israel, so the weeks reset on Sunday.
    signed_up_at = datetime(2026, 12, 5, 23, 30, tzinfo=UTC)

    assert reset_weekday(signed_up_at, ISRAEL) == 6


def test_the_closing_reply_carries_the_week_end_message_with_the_reset_day_of_signup(
    client: TestClient, clock: FakeClock
):
    signup(client)  # the fake clock starts on a Thursday in Israel
    part_id = start_part(client)
    send(client, part_id, "Hello.")

    body = send_until_the_week_closes(client, clock, part_id)

    assert body["week_end_message"].endswith("ואם לא, נתראה ביום חמישי.")


def test_the_reset_day_is_the_weekday_of_signup_even_when_the_week_closes_on_another_day(
    client: TestClient, clock: FakeClock
):
    clock.set_to(israel(2026, 12, 6, 10))  # a Sunday morning in Israel
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")

    body = send_until_the_week_closes(client, clock, part_id)

    assert body["week_closed"] is True
    assert body["week_end_message"].endswith("ואם לא, נתראה ביום ראשון.")


def test_no_week_end_message_while_the_budget_lasts(client: TestClient, clock: FakeClock):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    clock.advance(timedelta(minutes=3))

    body = send(client, part_id, "Still talking.").json()

    assert body["week_closed"] is False
    assert body["week_end_message"] is None


def test_no_week_end_message_after_a_stop_in_the_part(
    client: TestClient, clock: FakeClock, classifier: FakeClassifier
):
    # The distress protocol first: ERAN, a check-in clears the crisis, then the budget runs out.
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    classifier.answer(Level.CURRENT)
    assert send(client, part_id, "Synthetic message that triggers the stop.").json()["type"] == (
        "stop"
    )
    assert check_in(client, part_id, 8).status_code == 200
    classifier.answer(Level.NONE)

    body = send_until_the_week_closes(client, clock, part_id)

    assert body["week_closed"] is True
    assert body["week_end_message"] is None


def test_no_week_end_message_after_a_history_line_in_the_part(
    client: TestClient, clock: FakeClock, classifier: FakeClassifier
):
    # A history verdict shows the ERAN line discreetly, so it counts as help shown in this part.
    signup(client)
    part_id = start_part(client)
    classifier.answer(Level.HISTORY)
    send(client, part_id, "Synthetic message about the past.")
    classifier.answer(Level.NONE)

    body = send_until_the_week_closes(client, clock, part_id)

    assert body["week_closed"] is True
    assert body["week_end_message"] is None


def test_a_stop_that_closes_the_week_sends_the_stop_and_no_week_end_message(
    client: TestClient, clock: FakeClock, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    for _ in range(16):
        clock.advance(timedelta(minutes=3))
        send(client, part_id, "Still talking.")
    clock.advance(timedelta(minutes=3))
    classifier.answer(Level.CURRENT)

    body = send(client, part_id, "Synthetic message that triggers the stop.").json()

    assert body == {"type": "stop", "text": STOP_TEXT}
    assert send(client, part_id, "One more.").status_code == 409  # the stop closed the week
