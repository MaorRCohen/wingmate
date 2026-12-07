"""What each stored message keeps for later: its part, the classifier's reaction on the user's
message, and the card id of a cited research source. Synthetic data only (persona "Noa")."""

from fastapi.testclient import TestClient

from app.knowledge_client import ResearchHit
from app.listening import Reaction
from app.safety.classifier import Level
from fakes import FakeChatModel, FakeClassifier, FakeKnowledge
from helpers import send, signup, start_part, thread_messages


def test_a_user_message_keeps_the_classifier_reaction(
    client: TestClient, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    classifier.answer(Level.NONE, reaction=Reaction.WANTS_HELP)

    send(client, part_id, "Synthetic message asking for help.")

    user_message = thread_messages(client, part_id)[0]
    assert user_message.additional_kwargs["reaction"] == "wants_help"


def test_every_message_keeps_the_part_it_belongs_to(client: TestClient):
    signup(client)
    part_id = start_part(client)

    send(client, part_id, "Synthetic message.")

    user_message, reply = thread_messages(client, part_id)
    assert user_message.additional_kwargs["part_id"] == part_id
    assert reply.additional_kwargs["part_id"] == part_id


def test_a_stopped_message_keeps_its_text_reaction_and_part(
    client: TestClient, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    classifier.answer(Level.CURRENT, reaction=Reaction.NO_HELP)

    send(client, part_id, "Synthetic message that stops the talk.")

    user_message, stop_reply = thread_messages(client, part_id)
    assert user_message.content == "Synthetic message that stops the talk."
    assert user_message.additional_kwargs["reaction"] == "no_help"
    assert user_message.additional_kwargs["part_id"] == part_id
    assert stop_reply.additional_kwargs["part_id"] == part_id


def test_a_cited_research_source_keeps_its_card_id(
    client: TestClient, knowledge: FakeKnowledge, llm: FakeChatModel
):
    signup(client)
    part_id = start_part(client)
    knowledge.research = [
        ResearchHit(
            id=11,  # the research_doc row
            card_id=7,  # the card in the library file
            title="Synthetic study",
            url=None,
            evidence_level="medium",
            chunk_text="Synthetic excerpt.",
            score=0.9,
        )
    ]
    llm.drafts = [
        {"text": "A short walk may help [R1].", "cited_ids": ["R1"], "gives_advice": True}
    ]

    send(client, part_id, "Synthetic message.")

    reply = thread_messages(client, part_id)[1]
    assert reply.additional_kwargs["citations"][0]["card_id"] == 7
