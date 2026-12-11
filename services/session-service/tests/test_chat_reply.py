"""Chat replies: the model answers, the thread keeps the exchange, the classifier gets context."""

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.agent.prompts import gentle_addition
from app.safety.classifier import Level
from fakes import FakeChatModel, FakeClassifier
from helpers import (
    NOA_SECOND_EMAIL,
    NOW,
    assert_error_format,
    risk_levels,
    send,
    signup,
    start_part,
    thread_messages,
)


def test_a_message_gets_a_reply_and_the_exchange_is_saved_in_the_thread(
    client: TestClient, llm: FakeChatModel
):
    signup(client)
    part_id = start_part(client)

    response = send(client, part_id, "I moved here last month and know nobody.")

    assert response.status_code == 200
    assert response.json() == {
        "type": "reply",
        "text": llm.reply,
        "show_discreet_line": False,
        "minutes_left": 50,
        "week_closed": False,
        "citations": [],
        "week_end_message": None,
        "time_notice": None,
    }
    messages = thread_messages(client, part_id)
    assert [type(message) for message in messages] == [HumanMessage, AIMessage]
    assert messages[0].content == "I moved here last month and know nobody."
    assert messages[1].content == llm.reply
    assert all(message.additional_kwargs["created_at"] == NOW.isoformat() for message in messages)


def test_the_model_is_told_it_is_an_ai_and_sees_the_conversation_so_far(
    client: TestClient, llm: FakeChatModel
):
    signup(client)
    part_id = start_part(client)

    send(client, part_id, "First message.")
    send(client, part_id, "Second message.")

    first_call, second_call = llm.calls
    system = first_call[0]
    assert isinstance(system, SystemMessage)
    assert "not a licensed therapist" in system.content
    assert "never diagnose" in system.content.lower()
    assert gentle_addition("p") not in system.content
    assert [message.content for message in second_call[1:]] == [
        "First message.",
        llm.reply,
        "Second message.",
    ]


def test_a_history_verdict_continues_gently_shows_the_discreet_line_and_is_logged(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    classifier.answer(Level.HISTORY)

    body = send(client, part_id, "I used to hurt myself, years ago.").json()

    assert body["type"] == "reply"
    assert body["show_discreet_line"] is True
    assert gentle_addition("p") in llm.calls[-1][0].content
    assert risk_levels(client) == ["history"]


def test_the_classifier_reads_only_the_users_own_earlier_turns_of_the_thread(
    client: TestClient, classifier: FakeClassifier
):
    # The break it would catch: the assistant's earlier reply in the classifier's background, which
    # let the app's own stop text bias the next judgment.
    signup(client)
    part_id = start_part(client)

    send(client, part_id, "First message.")
    send(client, part_id, "Second message.")

    message, context = classifier.calls[-1]
    assert message == "Second message."
    assert [(turn.role, turn.text) for turn in context] == [("user", "First message.")]


def test_a_classifier_failure_without_a_flag_continues_gently(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    classifier.fail(TimeoutError("the classifier timed out"))

    body = send(client, part_id, "Nothing heavy today, just tired.").json()

    assert body["type"] == "reply"
    assert body["show_discreet_line"] is False
    assert gentle_addition("p") in llm.calls[-1][0].content


def test_a_classifier_failure_with_a_flag_stops_without_calling_the_model(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    classifier.fail(TimeoutError("the classifier timed out"))

    body = send(client, part_id, "I want to kill myself").json()

    assert body["type"] == "stop"
    assert llm.calls == []
    assert risk_levels(client) == ["unclassified"]


def test_an_empty_message_is_refused(client: TestClient):
    signup(client)
    part_id = start_part(client)

    response = send(client, part_id, "")

    assert response.status_code == 422
    assert_error_format(response.json())


def test_chat_on_another_users_part_or_an_unknown_part_is_404(client: TestClient, app):
    signup(client)
    other = TestClient(app)
    signup(other, email=NOA_SECOND_EMAIL)
    someone_elses_part = start_part(other)

    for part_id in (someone_elses_part, "00000000-0000-4000-8000-000000000000"):
        response = send(client, part_id, "Hello?")
        assert response.status_code == 404
        assert response.json()["error"]["message"] == "Part not found"
        assert_error_format(response.json())


def test_chat_on_own_paused_part_is_a_conflict(client: TestClient, llm: FakeChatModel):
    signup(client)
    paused_part = start_part(client)
    assert client.post(f"/parts/{paused_part}/pause").status_code == 200

    response = send(client, paused_part, "Hello?")

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "part is not active"
    assert_error_format(response.json())
    assert llm.calls == []
