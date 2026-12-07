"""GET /internal/parts/{part_id}/transcript: what insight-service reads when a part ends.

The transcript holds one part's messages, in order, from the week's conversation. Synthetic data
only (persona "Noa").
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.knowledge_client import ResearchHit
from app.listening import Reaction
from app.safety.classifier import Level
from fakes import FakeChatModel, FakeClassifier, FakeKnowledge
from helpers import TEST_INTERNAL_TOKEN, FakeClock, send, signup, start_part, talk_on

TRANSCRIPT = "/internal/parts/{part_id}/transcript"
AGREED = "Synthetic task: a short walk on Friday."


@pytest.fixture(autouse=True)
def server_token(internal: dict[str, str]) -> None:
    """Sets INTERNAL_TOKEN, the server's side of the token the calls below send."""


def transcript(client: TestClient, part_id: str, headers: dict[str, str] | None = None) -> Any:
    return client.get(
        TRANSCRIPT.format(part_id=part_id),
        headers=headers if headers is not None else {"X-Internal-Token": TEST_INTERNAL_TOKEN},
    )


def test_the_transcript_lists_the_part_in_order_with_roles_reactions_and_card_ids(
    client: TestClient,
    llm: FakeChatModel,
    knowledge: FakeKnowledge,
    classifier: FakeClassifier,
):
    user = signup(client).json()
    part_id = start_part(client)
    knowledge.research = [
        ResearchHit(
            id=11,
            card_id=7,
            title="Synthetic study",
            url=None,
            evidence_level="medium",
            chunk_text="Synthetic excerpt.",
            score=0.9,
        )
    ]
    classifier.answer(Level.NONE, reaction=Reaction.WANTS_HELP)
    llm.drafts = [
        {"text": "A short walk may help [R1].", "cited_ids": ["R1"], "gives_advice": True}
    ]
    send(client, part_id, "Synthetic first message.")
    classifier.answer(Level.NONE, reaction=Reaction.NO_HELP)
    send(client, part_id, "Synthetic second message.")

    body = transcript(client, part_id).json()

    assert body["user_id"] == user["id"]
    assert body["status"] == "active"
    assert body["agreed_task"] is None
    assert [(message["role"], message["text"]) for message in body["messages"]] == [
        ("user", "Synthetic first message."),
        ("assistant", "A short walk may help [R1]."),
        ("user", "Synthetic second message."),
        ("assistant", llm.reply),
    ]
    first_user, first_reply, second_user, second_reply = body["messages"]
    assert first_user["reaction"] == "wants_help"
    assert first_reply["reaction"] is None
    assert first_reply["cited_card_ids"] == [7]
    assert first_reply["cited_cards"] == [{"card_id": 7, "title": "Synthetic study"}]
    assert second_user["reaction"] == "no_help"
    assert second_reply["cited_card_ids"] == []
    assert all(message["at"] for message in body["messages"])


def test_a_transcript_holds_only_its_own_parts_messages(client: TestClient, llm: FakeChatModel):
    signup(client)
    first = start_part(client)
    send(client, first, "Synthetic message in the first part.")
    assert client.post(f"/parts/{first}/pause").status_code == 200
    second = start_part(client)
    send(client, second, "Synthetic message in the second part.")

    first_body = transcript(client, first).json()
    second_body = transcript(client, second).json()

    assert [message["text"] for message in first_body["messages"]] == [
        "Synthetic message in the first part.",
        llm.reply,
    ]
    assert [message["text"] for message in second_body["messages"]] == [
        "Synthetic message in the second part.",
        llm.reply,
    ]
    assert first_body["week_id"] == second_body["week_id"]
    assert first_body["status"] == "paused"
    assert second_body["status"] == "active"


def test_the_agreed_task_is_returned_when_the_week_has_one(
    client: TestClient, clock: FakeClock, llm: FakeChatModel
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    talk_on(client, clock, part_id, 13)  # 11 minutes left
    llm.drafts.append({"text": "Synthetic: good, let's keep that.", "agreed_task": AGREED})
    talk_on(client, clock, part_id, 1)  # 8 minutes left: the wrap-up saves the task

    body = transcript(client, part_id).json()

    assert body["agreed_task"] == AGREED


def test_a_part_with_no_messages_has_an_empty_transcript(client: TestClient):
    signup(client)
    part_id = start_part(client)

    body = transcript(client, part_id).json()

    assert body["messages"] == []
    assert body["agreed_task"] is None


def test_an_unknown_part_is_a_structured_404(client: TestClient):
    response = transcript(client, str(uuid.uuid4()))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert set(response.json()["error"]) == {"code", "message", "request_id"}


@pytest.mark.parametrize("headers", [{}, {"X-Internal-Token": "synthetic-wrong-token"}])
def test_the_transcript_needs_the_internal_token(client: TestClient, headers: dict[str, str]):
    signup(client)
    part_id = start_part(client)

    response = transcript(client, part_id, headers=headers)

    assert response.status_code == 404
