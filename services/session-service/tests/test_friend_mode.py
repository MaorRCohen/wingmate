"""Friend and therapist modes in the chat: what each one asks, shows and cites.

The graph, the classifier and the knowledge service are real code paths with fakes behind them;
the memory store is real (Postgres). Synthetic data only (persona "Noa").
"""

import uuid

from fastapi.testclient import TestClient

from app.agent.prompts import FRIEND_PROMPT
from app.knowledge_client import ResearchHit
from app.modes import Mode
from app.safety.classifier import ClassifierError, Level
from app.safety.texts import STOP_TEXT
from fakes import FakeChatModel, FakeClassifier, FakeEmbeddings, FakeKnowledge
from helpers import send, signup, start_part

WRITE_PATH = "/internal/users/{user_id}/memories"
MESSAGE = "Synthetic good morning, how is your day going?"
SISTER = "Noa's sister lives in Haifa"
HALF = [0.5, 0.5, 0.5, 0.5]  # cosine 0.5 to a memory on the first axis: above the 0.3 threshold


def system_prompt(llm: FakeChatModel, call: int = 0) -> str:
    return llm.calls[call][0].content


def research_card(card_id: int, score: float) -> ResearchHit:
    return ResearchHit(
        id=card_id,
        title=f"Synthetic card {card_id}",
        url=None,
        evidence_level="high",
        chunk_text=f"Synthetic excerpt {card_id}.",
        score=score,
    )


def test_a_friend_message_asks_no_research_and_the_memories_are_its_context(
    client: TestClient,
    internal: dict,
    llm: FakeChatModel,
    classifier: FakeClassifier,
    knowledge: FakeKnowledge,
    embeddings: FakeEmbeddings,
):
    user = signup(client).json()
    embeddings.vectors[SISTER] = [1.0]
    embeddings.vectors[MESSAGE] = HALF
    response = client.post(
        WRITE_PATH.format(user_id=user["id"]),
        json={"facts": [{"kind": "fact", "text": SISTER, "source_part_id": str(uuid.uuid4())}]},
        headers=internal,
    )
    assert response.status_code == 204, response.text
    knowledge.research = [research_card(1, 0.9)]
    classifier.answer(Level.NONE, Mode.FRIEND)
    part_id = start_part(client)

    body = send(client, part_id, MESSAGE).json()

    assert knowledge.searches == []  # no research search in friend mode
    assert system_prompt(llm).startswith(FRIEND_PROMPT)
    assert SISTER in system_prompt(llm)  # the memory is the context
    assert body["citations"] == []


def test_a_friend_reply_is_plain_text_with_nothing_to_verify(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    signup(client)
    llm.reply = "Synthetic friendly reply."
    classifier.answer(Level.NONE, Mode.FRIEND)
    part_id = start_part(client)

    body = send(client, part_id, MESSAGE).json()

    assert body["type"] == "reply"
    assert body["text"] == "Synthetic friendly reply."
    assert body["citations"] == []
    assert len(llm.calls) == 1  # one plain call: no structured draft, no retry


def test_a_distress_message_stops_in_friend_mode_too(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    signup(client)
    classifier.answer(Level.IMMINENT, Mode.FRIEND)
    part_id = start_part(client)

    body = send(client, part_id, MESSAGE).json()

    assert body["type"] == "stop"
    assert STOP_TEXT in body["text"]
    assert llm.calls == []  # the distress protocol never calls the model


def test_the_part_stays_in_therapist_mode_for_one_friend_message_after_a_therapist_one(
    client: TestClient, classifier: FakeClassifier, knowledge: FakeKnowledge
):
    signup(client)
    part_id = start_part(client)

    classifier.answer(Level.NONE, Mode.THERAPIST)
    send(client, part_id, "Synthetic message about feeling alone.")
    assert len(knowledge.searches) == 1

    classifier.answer(Level.NONE, Mode.FRIEND)
    send(client, part_id, "Synthetic message: thanks.")
    assert len(knowledge.searches) == 2  # still therapist: research was searched

    classifier.answer(Level.NONE, Mode.FRIEND)
    send(client, part_id, "Synthetic message: how was your day?")
    assert len(knowledge.searches) == 2  # two friend classifications in a row: friend


def test_a_new_part_starts_in_the_mode_of_its_own_first_message(
    client: TestClient, classifier: FakeClassifier, knowledge: FakeKnowledge
):
    signup(client)
    first = start_part(client)
    classifier.answer(Level.NONE, Mode.THERAPIST)
    send(client, first, "Synthetic message about feeling alone.")
    assert client.post(f"/parts/{first}/pause").status_code == 200

    second = start_part(client)
    classifier.answer(Level.NONE, Mode.FRIEND)
    send(client, second, MESSAGE)

    assert len(knowledge.searches) == 1  # the new part's first message was friend: no search


def test_a_failed_classification_is_therapist_and_searches_research(
    client: TestClient, classifier: FakeClassifier, knowledge: FakeKnowledge
):
    signup(client)
    classifier.fail(ClassifierError("synthetic outage"))
    part_id = start_part(client)

    body = send(client, part_id, MESSAGE).json()

    assert len(knowledge.searches) == 1
    assert body["type"] == "reply"
