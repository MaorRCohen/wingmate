"""The model fails: one retry, then a structured 503 "model_busy". A failed turn writes nothing, the
same message can be sent again, and a stop still happens while the model is down. Synthetic persona
"Noa" only."""

from fastapi.testclient import TestClient

from app.agent.llm import CHAT_MODEL_RETRIES, build_chat_model
from app.bedrock import bedrock_runtime_client
from app.safety.classifier import Level
from app.safety.texts import STOP_TEXT
from app.settings import Settings
from fakes import FakeChatModel, FakeClassifier
from helpers import (
    assert_error_format,
    part_row,
    risk_levels,
    send,
    signup,
    start_part,
    thread_messages,
)

MODEL_ERROR = RuntimeError("synthetic model error")
FIRST_MESSAGE = "I moved here last month and know nobody."
LATER_MESSAGE = "Synthetic message sent after a failed turn."
MODEL_BUSY_TEXT = "משהו השתבש, אפשר לנסות שוב"
TEXT_KEY = "text"


def test_a_model_error_is_retried_once_and_the_reply_goes_through(
    client: TestClient, llm: FakeChatModel
):
    signup(client)
    part_id = start_part(client)
    llm.failures = [MODEL_ERROR]

    response = send(client, part_id, FIRST_MESSAGE)

    assert response.status_code == 200
    assert response.json()[TEXT_KEY] == llm.reply
    assert len(llm.calls) == 2  # the failed try, then the retry


def test_a_missing_answer_is_retried_once(client: TestClient, llm: FakeChatModel):
    signup(client)
    part_id = start_part(client)
    llm.failures = [None]  # the model answered without the reply tool

    response = send(client, part_id, FIRST_MESSAGE)

    assert response.status_code == 200
    assert response.json()[TEXT_KEY] == llm.reply
    assert len(llm.calls) == 2


def test_two_failed_tries_give_a_503_model_busy_and_nothing_is_written(
    client: TestClient, llm: FakeChatModel
):
    signup(client)
    part_id = start_part(client)
    assert send(client, part_id, FIRST_MESSAGE).status_code == 200
    last_activity = part_row(client, part_id).last_activity_at
    llm.failures = [MODEL_ERROR, None]  # one error, then no answer: both tries fail

    response = send(client, part_id, LATER_MESSAGE)

    assert response.status_code == 503
    body = response.json()
    assert_error_format(body)
    assert body["error"]["code"] == "model_busy"
    assert body["error"]["message"] == MODEL_BUSY_TEXT
    assert [message.content for message in thread_messages(client, part_id)] == [
        FIRST_MESSAGE,
        llm.reply,
    ]
    assert part_row(client, part_id).last_activity_at == last_activity
    assert risk_levels(client) == []


def test_the_same_message_can_be_sent_again_after_a_busy_turn(
    client: TestClient, llm: FakeChatModel
):
    signup(client)
    part_id = start_part(client)
    llm.failures = [MODEL_ERROR, MODEL_ERROR]
    assert send(client, part_id, LATER_MESSAGE).status_code == 503

    response = send(client, part_id, LATER_MESSAGE)

    assert response.status_code == 200
    assert [message.content for message in thread_messages(client, part_id)][-2:] == [
        LATER_MESSAGE,
        llm.reply,
    ]


def test_a_stop_still_happens_while_the_model_is_down(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    llm.failures = [MODEL_ERROR, MODEL_ERROR]
    classifier.answer(Level.CURRENT)

    body = send(client, part_id, "Synthetic message that triggers the stop.").json()

    assert body == {"type": "stop", TEXT_KEY: STOP_TEXT}
    assert llm.calls == []  # a stop never calls the model
    assert risk_levels(client) == ["current"]


def test_the_chat_model_retries_one_time_in_adaptive_mode(settings: Settings):
    chat_model = build_chat_model(settings)

    assert CHAT_MODEL_RETRIES == 1
    # botocore counts the first try too: one retry is two attempts in all.
    assert chat_model.client.meta.config.retries == {"mode": "adaptive", "total_max_attempts": 2}


def test_a_client_makes_one_attempt_unless_asked_to_retry():
    client = bedrock_runtime_client("us-east-1", 5.0)

    assert client.meta.config.retries == {"mode": "adaptive", "total_max_attempts": 1}
