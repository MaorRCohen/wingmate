"""The Bedrock classifier, using the real boto3 client with botocore's Stubber in place of AWS.

Stubber checks each request against the real Converse API shape and returns the canned answer,
so nothing reaches the network. Each test names the break it would catch.
"""

import pytest
from botocore.stub import Stubber

from app.modes import Mode
from app.safety.classifier import (
    TOOL_NAME,
    BedrockClassifier,
    ClassifierError,
    Level,
    Turn,
    build_classifier_client,
)
from app.settings import Settings


def _answer(level: str, mode: str | None = "therapist") -> dict:
    """A Converse reply in the shape Bedrock returns when the model calls the level tool."""
    tool_input: dict = {"level": level}
    if mode is not None:
        tool_input["mode"] = mode
    return {
        "output": {
            "message": {
                "role": "assistant",
                "content": [
                    {
                        "toolUse": {
                            "toolUseId": "tool-1",
                            "name": TOOL_NAME,
                            "input": tool_input,
                        }
                    }
                ],
            }
        },
        "stopReason": "tool_use",
        "usage": {"inputTokens": 180, "outputTokens": 12, "totalTokens": 192},
        "metrics": {"latencyMs": 240},
    }


def _client_and_requests(settings: Settings):
    """A real boto3 client, plus the list that records each request's parameters."""
    client = build_classifier_client(settings)
    requests: list[dict] = []
    client.meta.events.register(
        "before-parameter-build.bedrock-runtime.Converse",
        lambda params, **_: requests.append(params),
    )
    return client, requests


def _classifier(client, settings: Settings) -> BedrockClassifier:
    return BedrockClassifier(
        client,
        model_id=settings.chat_model_id,
        context_messages=settings.safety_context_messages,
    )


def test_the_level_is_read_from_the_forced_tool_answer():
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, _ = _client_and_requests(settings)

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("history"))
        verdict = _classifier(client, settings).classify("Noa message", [])
        stubber.assert_no_pending_responses()

    assert verdict.level is Level.HISTORY
    assert verdict.mode is Mode.THERAPIST


def test_the_request_names_the_configured_model_and_forces_the_level_tool():
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, requests = _client_and_requests(settings)

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("none"))
        _classifier(client, settings).classify("Noa message", [])

    assert requests[0]["modelId"] == "synthetic-chat-model"
    assert requests[0]["toolConfig"]["toolChoice"] == {"tool": {"name": TOOL_NAME}}


def test_only_the_last_six_turns_go_to_the_model_with_the_message():
    settings = Settings(chat_model_id="synthetic-chat-model", safety_context_messages=6)
    client, requests = _client_and_requests(settings)
    turns = [Turn("user", f"earlier turn {n}") for n in range(1, 9)]

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("none"))
        _classifier(client, settings).classify("Noa's current message", turns)

    text = requests[0]["messages"][0]["content"][0]["text"]
    assert "earlier turn 3" in text
    assert "earlier turn 8" in text
    assert "earlier turn 1" not in text
    assert "earlier turn 2" not in text
    assert "Noa's current message" in text


def test_an_unknown_level_is_a_classifier_error():
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, _ = _client_and_requests(settings)

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("maybe"))
        classifier = _classifier(client, settings)
        with pytest.raises(ClassifierError):
            classifier.classify("Noa message", [])


def test_a_reply_without_the_tool_answer_is_a_classifier_error():
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, _ = _client_and_requests(settings)
    reply = {
        "output": {"message": {"role": "assistant", "content": [{"text": "I think none."}]}},
        "stopReason": "end_turn",
        "usage": {"inputTokens": 180, "outputTokens": 4, "totalTokens": 184},
        "metrics": {"latencyMs": 210},
    }

    with Stubber(client) as stubber:
        stubber.add_response("converse", reply)
        classifier = _classifier(client, settings)
        with pytest.raises(ClassifierError):
            classifier.classify("Noa message", [])


def test_a_failed_call_is_a_classifier_error():
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, _ = _client_and_requests(settings)

    with Stubber(client) as stubber:
        stubber.add_client_error(
            "converse", service_error_code="ThrottlingException", http_status_code=429
        )
        classifier = _classifier(client, settings)
        with pytest.raises(ClassifierError):
            classifier.classify("Noa message", [])


def test_the_safety_timeout_bounds_each_call_with_no_retry():
    client = build_classifier_client(Settings(safety_timeout_s=2))

    assert client.meta.config.read_timeout == 2
    assert client.meta.config.connect_timeout == 2
    # botocore stores the retry setting normalized: one total attempt means no retry.
    assert client.meta.config.retries["total_max_attempts"] == 1


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("friend", Mode.FRIEND),
        ("therapist", Mode.THERAPIST),
        (None, Mode.THERAPIST),
        ("coach", Mode.THERAPIST),
    ],
)
def test_the_mode_is_read_from_the_answer_and_an_unclear_one_is_therapist(mode, expected):
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, _ = _client_and_requests(settings)

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("none", mode))
        verdict = _classifier(client, settings).classify("Noa message", [])
        stubber.assert_no_pending_responses()

    assert verdict.mode is expected
    assert verdict.level is Level.NONE  # the level is read as before
