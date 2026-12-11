"""The 10-minute notice: once a week, when the minutes left first drop to 10 or less. It is a system
notice, not a model reply. Synthetic persona "Noa" only.

Each message 3 minutes apart uses 3 minutes: 14 messages after the first leave 8 minutes."""

from fastapi.testclient import TestClient

from app.safety.classifier import Level
from fakes import FakeClassifier
from helpers import FakeClock, check_in, make_premium, send, signup, start_part, talk_on

NOTICE_TEXT = "נשארו לנו עוד 10 דקות השבוע 💙 אם רוצים יותר זמן, אפשר לעבור ל-Premium 😊"
NOTICE_AFTER_ALERT = "נשארו לנו עוד 10 דקות השבוע 💙"


def test_the_notice_comes_once_when_the_minutes_left_first_drop_to_ten_or_less(
    client: TestClient, clock: FakeClock
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")

    bodies = talk_on(client, clock, part_id, 15)

    assert bodies[12]["minutes_left"] == 11
    assert bodies[12]["time_notice"] is None
    assert bodies[13]["minutes_left"] == 8
    assert bodies[13]["time_notice"] == {"text": NOTICE_TEXT, "premium_link": "/premium"}
    assert all(body["time_notice"] is None for i, body in enumerate(bodies) if i != 13)


def test_after_a_risk_alert_in_the_part_the_notice_has_no_premium_link(
    client: TestClient, clock: FakeClock, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    classifier.answer(Level.HISTORY)
    send(client, part_id, "Synthetic message about the past.")
    classifier.answer(Level.NONE)

    bodies = talk_on(client, clock, part_id, 14)

    assert bodies[13]["time_notice"] == {"text": NOTICE_AFTER_ALERT, "premium_link": None}


def test_a_premium_user_never_gets_the_notice(client: TestClient, clock: FakeClock):
    user_id = signup(client).json()["id"]
    make_premium(client, user_id)
    part_id = start_part(client)
    send(client, part_id, "Hello.")

    bodies = talk_on(client, clock, part_id, 15)

    assert bodies[13]["minutes_left"] == 8
    assert all(body["time_notice"] is None for body in bodies)


def test_a_stop_in_the_last_minutes_does_not_use_up_the_notice(
    client: TestClient, clock: FakeClock, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    talk_on(client, clock, part_id, 13)  # 11 minutes left
    classifier.answer(Level.CURRENT)
    stopped = talk_on(client, clock, part_id, 1)[0]
    assert stopped["type"] == "stop"
    assert "time_notice" not in stopped
    assert check_in(client, part_id, 8).status_code == 200
    classifier.answer(Level.NONE)

    after = talk_on(client, clock, part_id, 1)[0]

    assert after["minutes_left"] == 5
    # The stop is a risk alert in this part, so the notice comes without the Premium link.
    assert after["time_notice"] == {"text": NOTICE_AFTER_ALERT, "premium_link": None}
