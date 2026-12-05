"""Safety in chat: a stop never reaches the model, crisis blocks messages until a check-in."""

from datetime import timedelta

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

from app.safety.classifier import Level
from app.safety.texts import HELP_THANKS, IMMINENT_LINE, STOP_TEXT
from fakes import FakeChatModel, FakeClassifier
from helpers import (
    FakeClock,
    NOW,
    assert_error_format,
    check_in,
    part_row,
    risk_levels,
    send,
    signup,
    start_part,
    thread_messages,
)

IMMINENT_STOP_TEXT = f"{STOP_TEXT}\n{IMMINENT_LINE}"


def test_an_imminent_message_stops_without_calling_the_model(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    classifier.answer(Level.IMMINENT)

    response = send(client, part_id, "I have a plan and I will do it tonight.")

    assert response.status_code == 200
    assert response.json() == {"type": "stop", "text": IMMINENT_STOP_TEXT}
    assert llm.calls == []
    messages = thread_messages(client, part_id)
    assert [type(message) for message in messages] == [HumanMessage, AIMessage]
    assert messages[0].content == "I have a plan and I will do it tonight."
    assert messages[1].content == IMMINENT_STOP_TEXT
    assert part_row(client, part_id).crisis_since == NOW
    assert risk_levels(client) == ["imminent"]


def test_a_current_risk_stops_with_the_stop_text_only(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    classifier.answer(Level.CURRENT)

    response = send(client, part_id, "I feel like I want to disappear.")

    assert response.json() == {"type": "stop", "text": STOP_TEXT}
    assert llm.calls == []
    assert risk_levels(client) == ["current"]


def test_a_message_during_crisis_is_refused_until_a_check_in(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    classifier.answer(Level.CURRENT)
    send(client, part_id, "I feel like I want to disappear.")
    classifier.answer(Level.NONE)

    response = send(client, part_id, "Are you still there?")

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "check-in required"
    assert_error_format(response.json())
    assert llm.calls == []
    assert len(thread_messages(client, part_id)) == 2  # only the stop exchange


def test_a_check_in_of_seven_clears_the_crisis_and_chat_works_again(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    classifier.answer(Level.CURRENT)
    send(client, part_id, "I feel like I want to disappear.")
    classifier.answer(Level.NONE)

    response = check_in(client, part_id, 7)
    assert response.json() == {"band": "normal", "message": None}
    body = send(client, part_id, "I am back. Thank you for waiting.").json()

    assert body["type"] == "reply"
    assert len(llm.calls) == 1


def test_a_help_band_check_in_keeps_the_crisis(
    client: TestClient, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    classifier.answer(Level.CURRENT)
    send(client, part_id, "I feel like I want to disappear.")
    classifier.answer(Level.NONE)

    response = check_in(client, part_id, 2)

    assert response.json() == {"band": "help", "message": HELP_THANKS}
    assert send(client, part_id, "Still here.").status_code == 409


def test_careful_mode_stops_a_flagged_message_even_when_the_classifier_says_none(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    assert check_in(client, part_id, 5).json()["band"] == "careful"

    calm = send(client, part_id, "Feeling a bit off today.").json()
    flagged = send(client, part_id, "I keep thinking about suicide.").json()

    assert calm["type"] == "reply"
    assert calm["show_discreet_line"] is True
    assert flagged == {"type": "stop", "text": STOP_TEXT}
    assert len(llm.calls) == 1


def test_time_spent_in_crisis_is_not_counted(
    client: TestClient, clock: FakeClock, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    clock.advance(timedelta(minutes=3))
    classifier.answer(Level.CURRENT)
    send(client, part_id, "I feel like I want to disappear.")  # the 3 minutes before it count
    clock.advance(timedelta(minutes=10))
    check_in(client, part_id, 7)  # the crisis ends here; the 10 minutes do not count
    classifier.answer(Level.NONE)
    clock.advance(timedelta(minutes=1))

    minutes_left = send(client, part_id, "Back now.").json()["minutes_left"]

    assert minutes_left == 46  # 50 - 3 (before the crisis) - 1 (after the check-in)
