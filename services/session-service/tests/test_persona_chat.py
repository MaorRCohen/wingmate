"""One persona in the chat: what a light and a deep message ask, show and cite, and when the library
is asked for at all.

The graph, the classifier and the knowledge service are real code paths with fakes behind them;
the memory store is real (Postgres). Synthetic data only (persona "Noa").
"""

import uuid

from fastapi.testclient import TestClient

from app.agent.prompts import (
    CITATION_RULES,
    DEEP_ADDITION,
    LIGHT_ADDITION,
    MEMORY_RULES,
    NO_SOURCES_RULES,
    PERSONA,
)
from app.depth import Depth
from app.knowledge_client import ResearchHit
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


def remember_sister(client: TestClient, internal: dict, embeddings: FakeEmbeddings) -> str:
    """Writes SISTER as one of Noa's memories; MESSAGE is close to it. Returns the user id."""
    user = signup(client).json()
    embeddings.vectors[SISTER] = [1.0]
    embeddings.vectors[MESSAGE] = HALF
    response = client.post(
        WRITE_PATH.format(user_id=user["id"]),
        json={"facts": [{"kind": "fact", "text": SISTER, "source_part_id": str(uuid.uuid4())}]},
        headers=internal,
    )
    assert response.status_code == 204, response.text
    return user["id"]


def test_a_light_message_without_the_library_asks_no_knowledge_service_and_memories_are_context(
    client: TestClient,
    internal: dict,
    llm: FakeChatModel,
    classifier: FakeClassifier,
    knowledge: FakeKnowledge,
    embeddings: FakeEmbeddings,
):
    remember_sister(client, internal, embeddings)
    knowledge.research = [research_card(1, 0.9)]
    classifier.answer(Level.NONE, Depth.LIGHT, needs_library=False)
    part_id = start_part(client)

    body = send(client, part_id, MESSAGE).json()

    assert knowledge.searches == []  # no research search
    assert knowledge.answer_requests == []  # no questionnaire call either
    prompt = system_prompt(llm)
    assert prompt.startswith(PERSONA)
    assert LIGHT_ADDITION in prompt
    assert MEMORY_RULES in prompt and SISTER in prompt  # the memory is the context
    assert NO_SOURCES_RULES in prompt  # nothing to cite, so no advice
    assert body["citations"] == []


def test_a_light_reply_without_the_library_is_one_call_with_no_citations(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    signup(client)
    llm.reply = "Synthetic friendly reply."
    classifier.answer(Level.NONE, Depth.LIGHT, needs_library=False)
    part_id = start_part(client)

    body = send(client, part_id, MESSAGE).json()

    assert body["type"] == "reply"
    assert body["text"] == "Synthetic friendly reply."
    assert body["citations"] == []
    assert len(llm.calls) == 1  # one call: no retry, nothing to verify


def test_a_light_message_that_needs_the_library_mentions_a_card_casually_and_cites_it(
    client: TestClient,
    llm: FakeChatModel,
    classifier: FakeClassifier,
    knowledge: FakeKnowledge,
):
    signup(client)
    knowledge.research = [research_card(1, 0.9)]
    llm.drafts = [{"text": "Synthetic group idea [R1].", "cited_ids": ["R1"]}]
    classifier.answer(Level.NONE, Depth.LIGHT, needs_library=True)
    part_id = start_part(client)

    body = send(client, part_id, "Synthetic message: I want to meet people here.").json()

    assert len(knowledge.searches) == 1
    prompt = system_prompt(llm)
    assert LIGHT_ADDITION in prompt
    assert CITATION_RULES in prompt and "Synthetic card 1" in prompt
    assert body["text"] == "Synthetic group idea [R1]."
    assert [citation["kind"] for citation in body["citations"]] == ["research"]


def test_a_light_reply_never_cites_a_memory(
    client: TestClient,
    internal: dict,
    llm: FakeChatModel,
    classifier: FakeClassifier,
    embeddings: FakeEmbeddings,
):
    remember_sister(client, internal, embeddings)
    llm.drafts = [{"text": "Your sister is in Haifa [M1].", "cited_ids": ["M1"]}]
    classifier.answer(Level.NONE, Depth.LIGHT, needs_library=False)
    part_id = start_part(client)

    body = send(client, part_id, MESSAGE).json()

    assert body["citations"] == []  # M1 is not a source for a light reply: it is dropped
    assert "[M1]" not in body["text"]


def test_a_deep_message_may_cite_its_memory(
    client: TestClient,
    internal: dict,
    llm: FakeChatModel,
    classifier: FakeClassifier,
    embeddings: FakeEmbeddings,
):
    remember_sister(client, internal, embeddings)
    llm.drafts = [{"text": "You mentioned your sister is in Haifa [M1].", "cited_ids": ["M1"]}]
    classifier.answer(Level.NONE, Depth.DEEP, needs_library=False)
    part_id = start_part(client)

    body = send(client, part_id, MESSAGE).json()

    assert DEEP_ADDITION in system_prompt(llm)
    assert [citation["kind"] for citation in body["citations"]] == ["memory"]


def test_a_distress_message_stops_in_light_mode_too(
    client: TestClient,
    llm: FakeChatModel,
    classifier: FakeClassifier,
    knowledge: FakeKnowledge,
):
    signup(client)
    classifier.answer(Level.IMMINENT, Depth.LIGHT, needs_library=False)
    part_id = start_part(client)

    body = send(client, part_id, MESSAGE).json()

    assert body["type"] == "stop"
    assert STOP_TEXT in body["text"]
    assert llm.calls == []  # the distress protocol never calls the model
    assert knowledge.searches == []


def test_the_part_stays_deep_for_one_light_message_after_a_deep_one(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)

    classifier.answer(Level.NONE, Depth.DEEP)
    send(client, part_id, "Synthetic message about feeling alone.")
    classifier.answer(Level.NONE, Depth.LIGHT)
    send(client, part_id, "Synthetic message: thanks.")
    assert DEEP_ADDITION in system_prompt(llm, call=1)  # one light message is not enough

    classifier.answer(Level.NONE, Depth.LIGHT)
    send(client, part_id, "Synthetic message: how was your day?")
    assert LIGHT_ADDITION in system_prompt(llm, call=2)  # two light messages in a row: light


def test_a_new_part_starts_in_the_depth_of_its_own_first_message(
    client: TestClient, classifier: FakeClassifier, knowledge: FakeKnowledge
):
    signup(client)
    first = start_part(client)
    classifier.answer(Level.NONE, Depth.DEEP)
    send(client, first, "Synthetic message about feeling alone.")
    assert client.post(f"/parts/{first}/pause").status_code == 200

    second = start_part(client)
    classifier.answer(Level.NONE, Depth.LIGHT, needs_library=False)
    send(client, second, MESSAGE)

    assert len(knowledge.searches) == 1  # only the first part's deep message searched the library


def test_a_failed_classification_is_deep_and_searches_the_library(
    client: TestClient,
    llm: FakeChatModel,
    classifier: FakeClassifier,
    knowledge: FakeKnowledge,
):
    signup(client)
    classifier.fail(ClassifierError("synthetic outage"))
    part_id = start_part(client)

    body = send(client, part_id, MESSAGE).json()

    assert len(knowledge.searches) == 1
    assert DEEP_ADDITION in system_prompt(llm)
    assert body["type"] == "reply"
