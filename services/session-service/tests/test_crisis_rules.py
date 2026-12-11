"""The crisis rules at the API: a pause waits for a check-in, /budget says so, and a check-in
reaches a part in crisis even when the stop that started the crisis closed the week. Synthetic
persona "Noa".

A check-in is still the only thing that clears a crisis, and a closed part outside a crisis still
refuses a check-in."""

from datetime import timedelta

from fastapi.testclient import TestClient

from app.safety.classifier import Level
from app.safety.texts import STOP_TEXT
from fakes import FakeClassifier
from helpers import FakeClock, assert_error_format, check_in, part_row, send, signup, start_part

IN_CRISIS = "in_crisis"
BUDGET_PATH = "/budget"
IN_CRISIS_FIELD = "in_crisis"
CRISIS_PART_FIELD = "crisis_part_id"
MINUTES_BETWEEN_MESSAGES = timedelta(minutes=3)
MESSAGES_TO_USE_THE_WEEK = 17  # the first message adds nothing; 17 gaps of 3 minutes are 51 minutes


def stop_the_part(client: TestClient, classifier: FakeClassifier, part_id: str) -> None:
    classifier.answer(Level.CURRENT)
    body = send(client, part_id, "Synthetic message that triggers the stop.").json()
    assert body == {"type": "stop", "text": STOP_TEXT}


def send_into_the_stop_that_closes_the_week(
    client: TestClient, clock: FakeClock, classifier: FakeClassifier, part_id: str
) -> None:
    """The week's minutes run out on the message that is also the stop (see the week-end tests)."""
    send(client, part_id, "Hello.")
    for _ in range(MESSAGES_TO_USE_THE_WEEK - 1):
        clock.advance(MINUTES_BETWEEN_MESSAGES)
        send(client, part_id, "Still talking.")
    clock.advance(MINUTES_BETWEEN_MESSAGES)
    stop_the_part(client, classifier, part_id)


def send_until_the_week_closes(client: TestClient, clock: FakeClock, part_id: str) -> None:
    send(client, part_id, "Hello.")
    for _ in range(MESSAGES_TO_USE_THE_WEEK):
        clock.advance(MINUTES_BETWEEN_MESSAGES)
        send(client, part_id, "Still talking.")


def test_a_pause_during_crisis_is_refused_with_its_own_code_and_the_part_stays_active(
    client: TestClient, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    stop_the_part(client, classifier, part_id)

    response = client.post(f"/parts/{part_id}/pause")

    assert response.status_code == 409
    body = response.json()
    assert_error_format(body)
    assert body["error"]["code"] == IN_CRISIS
    assert part_row(client, part_id).status == "active"
    assert part_row(client, part_id).crisis_since is not None


def test_a_pause_is_allowed_again_once_a_check_in_has_cleared_the_crisis(
    client: TestClient, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    stop_the_part(client, classifier, part_id)
    check_in(client, part_id, 8)

    response = client.post(f"/parts/{part_id}/pause")

    assert response.status_code == 200
    assert response.json()["status"] == "paused"


def test_budget_says_in_crisis_while_the_active_part_is_in_crisis(
    client: TestClient, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    assert client.get(BUDGET_PATH).json()[IN_CRISIS_FIELD] is False

    stop_the_part(client, classifier, part_id)
    assert client.get(BUDGET_PATH).json()[IN_CRISIS_FIELD] is True

    check_in(client, part_id, 8)
    assert client.get(BUDGET_PATH).json()[IN_CRISIS_FIELD] is False


def test_a_stop_that_closes_the_week_reports_in_crisis_with_its_part(
    client: TestClient, clock: FakeClock, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    send_into_the_stop_that_closes_the_week(client, clock, classifier, part_id)

    body = client.get(BUDGET_PATH).json()

    assert body["week_closed"] is True
    assert body["active_part_id"] is None  # the stop closed the week, so no part is active
    assert body[IN_CRISIS_FIELD] is True
    assert body[CRISIS_PART_FIELD] == part_id


def test_after_the_check_in_the_week_that_a_stop_closed_is_no_longer_in_crisis(
    client: TestClient, clock: FakeClock, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    send_into_the_stop_that_closes_the_week(client, clock, classifier, part_id)
    check_in(client, part_id, 8)

    body = client.get(BUDGET_PATH).json()

    assert body[IN_CRISIS_FIELD] is False
    assert body[CRISIS_PART_FIELD] is None


def test_a_check_in_after_a_stop_that_closed_the_week_clears_the_crisis(
    client: TestClient, clock: FakeClock, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    send_into_the_stop_that_closes_the_week(client, clock, classifier, part_id)
    assert part_row(client, part_id).status == "closed"

    response = check_in(client, part_id, 8)

    assert response.status_code == 200
    assert response.json() == {"band": "normal", "message": None}
    assert part_row(client, part_id).crisis_since is None
    assert part_row(client, part_id).status == "closed"


def test_a_closed_part_outside_a_crisis_still_refuses_a_check_in(
    client: TestClient, clock: FakeClock
):
    signup(client)
    part_id = start_part(client)
    send_until_the_week_closes(client, clock, part_id)
    assert part_row(client, part_id).crisis_since is None

    response = check_in(client, part_id, 8)

    assert response.status_code == 409
    assert_error_format(response.json())
    assert response.json()["error"]["message"] == "part is not active"
