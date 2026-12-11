"""The next talk: the first message of a part takes insight-service's background once; the reply
opens the talk from it; a failure of insight-service means no background and a working chat.

The model and insight-service are fakes. Synthetic data only (persona "Noa").
"""

from typing import Any
from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.agent.prompts import NEXT_TALK_RULES
from app.insight_client import InsightUnavailable
from fakes import FakeChatModel
from helpers import send, signup, start_part

TOPICS = "Synthetic topic: a hard week at work"
TASK = "Synthetic task: a short walk on Friday"


def background(topics: str = TOPICS, task: str | None = TASK) -> dict[str, Any]:
    return {
        "part": {"topics": topics, "feelings": ["sadness"]},
        "task": None
        if task is None
        else {"week_id": "00000000-0000-4000-8000-00000000b001", "text": task},
    }


def system_prompt(llm: FakeChatModel, call: int = 0) -> str:
    return llm.calls[call][0].content


def test_the_first_message_of_a_part_asks_insight_once(client: TestClient, insight: Mock):
    insight.latest.return_value = background()
    signup(client)
    part_id = start_part(client)

    send(client, part_id, "Synthetic first message.")
    send(client, part_id, "Synthetic second message.")

    assert insight.latest.call_count == 1


def test_the_first_reply_opens_the_talk_from_the_background_and_asks_about_the_task(
    client: TestClient, insight: Mock, llm: FakeChatModel
):
    insight.latest.return_value = background()
    signup(client)
    part_id = start_part(client)

    send(client, part_id, "Synthetic first message.")

    prompt = system_prompt(llm)
    assert NEXT_TALK_RULES in prompt
    assert TOPICS in prompt
    assert TASK in prompt
    assert "עצב" in prompt  # the feeling's Hebrew label, not its id


def test_later_replies_of_the_part_use_the_background_without_opening_again(
    client: TestClient, insight: Mock, llm: FakeChatModel
):
    insight.latest.return_value = background()
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Synthetic first message.")

    send(client, part_id, "Synthetic second message.")

    prompt = system_prompt(llm, call=1)
    assert TOPICS in prompt
    assert NEXT_TALK_RULES not in prompt


def test_a_new_part_takes_its_own_background_not_the_earlier_one(
    client: TestClient, insight: Mock, llm: FakeChatModel
):
    insight.latest.return_value = background()
    signup(client)
    first = start_part(client)
    send(client, first, "Synthetic first message.")
    assert client.post(f"/parts/{first}/pause").status_code == 200
    insight.latest.return_value = None  # nothing new to start from

    second = start_part(client)
    send(client, second, "Synthetic message in the second part.")

    prompt = system_prompt(llm, call=1)
    assert TOPICS not in prompt
    assert NEXT_TALK_RULES not in prompt


def test_insight_down_the_chat_still_answers_without_a_background(
    client: TestClient, insight: Mock, llm: FakeChatModel
):
    insight.latest.side_effect = InsightUnavailable("synthetic outage")
    signup(client)
    part_id = start_part(client)

    response = send(client, part_id, "Synthetic first message.")

    assert response.status_code == 200
    assert response.json()["text"] == llm.reply
    assert TOPICS not in system_prompt(llm)


def test_an_answer_of_the_wrong_shape_means_no_background(
    client: TestClient, insight: Mock, llm: FakeChatModel
):
    insight.latest.return_value = ["not", "an", "object"]
    signup(client)
    part_id = start_part(client)

    response = send(client, part_id, "Synthetic first message.")

    assert response.status_code == 200
    assert NEXT_TALK_RULES not in system_prompt(llm)


def test_an_empty_background_is_no_background(
    client: TestClient, insight: Mock, llm: FakeChatModel
):
    insight.latest.return_value = {"part": None, "task": None}
    signup(client)
    part_id = start_part(client)

    send(client, part_id, "Synthetic first message.")

    assert NEXT_TALK_RULES not in system_prompt(llm)
