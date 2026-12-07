"""The Bedrock summary call: its request and how its answer is read. No network: a fake client.

Synthetic data only (persona "Noa").
"""

import json
from typing import Any

import pytest
from app.model import MODEL_ID, TOOL_NAME, BedrockSummaryModel, SummaryModelError


class FakeConverseClient:
    def __init__(self, reply: dict[str, Any] | None = None, error: Exception | None = None):
        self.reply = reply
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def converse(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        assert self.reply is not None
        return self.reply


def tool_answer(tool_input: dict[str, Any]) -> dict[str, Any]:
    return {
        "output": {
            "message": {
                "role": "assistant",
                "content": [
                    {"toolUse": {"toolUseId": "t1", "name": TOOL_NAME, "input": tool_input}}
                ],
            }
        },
        "usage": {"inputTokens": 120, "outputTokens": 40},
    }


GOOD_INPUT = {
    "topics": "Synthetic topic.",
    "feelings": ["sadness"],
    "helped_cards": [3],
    "user_tips": ["Synthetic tip"],
}


def test_the_call_uses_the_summary_model_and_sends_no_temperature():
    client = FakeConverseClient(tool_answer(GOOD_INPUT))

    BedrockSummaryModel(client, model_id=MODEL_ID).summarize("Synthetic prompt.")

    (call,) = client.calls
    assert call["modelId"] == "us.anthropic.claude-haiku-5-5"
    assert "temperature" not in json.dumps(call)
    assert set(call["inferenceConfig"]) == {"maxTokens"}


def test_the_call_forces_the_summary_tool():
    client = FakeConverseClient(tool_answer(GOOD_INPUT))

    BedrockSummaryModel(client, model_id=MODEL_ID).summarize("Synthetic prompt.")

    assert client.calls[0]["toolConfig"]["toolChoice"] == {"tool": {"name": TOOL_NAME}}


def test_the_tool_answer_is_read_into_a_draft_with_the_token_counts():
    client = FakeConverseClient(tool_answer(GOOD_INPUT))

    reply = BedrockSummaryModel(client, model_id=MODEL_ID).summarize("Synthetic prompt.")

    assert reply.draft.topics == "Synthetic topic."
    assert reply.draft.feelings == ["sadness"]
    assert reply.draft.helped_cards == [3]
    assert reply.draft.user_tips == ["Synthetic tip"]
    assert (reply.usage.input_tokens, reply.usage.output_tokens) == (120, 40)


def test_a_reply_without_the_tool_answer_is_a_model_error():
    text_only = {
        "output": {"message": {"role": "assistant", "content": [{"text": "Synthetic."}]}},
        "usage": {"inputTokens": 1, "outputTokens": 1},
    }

    model = BedrockSummaryModel(FakeConverseClient(text_only), model_id=MODEL_ID)

    with pytest.raises(SummaryModelError):
        model.summarize("p")


def test_a_tool_answer_of_the_wrong_shape_is_a_model_error():
    bad = {**GOOD_INPUT, "helped_cards": "three"}

    model = BedrockSummaryModel(FakeConverseClient(tool_answer(bad)), model_id=MODEL_ID)

    with pytest.raises(SummaryModelError):
        model.summarize("p")


def test_a_bedrock_error_is_a_model_error():
    client = FakeConverseClient(error=RuntimeError("synthetic bedrock outage"))
    model = BedrockSummaryModel(client, model_id=MODEL_ID)

    with pytest.raises(SummaryModelError):
        model.summarize("Synthetic prompt.")
