"""Listen first, through the chat: what a deep part asks and offers, and which research the
search may use. The graph, the classifier and the knowledge service are real code paths with fakes
behind them. Synthetic data only (persona "Noa").
"""

from fastapi.testclient import TestClient

from app.agent.prompts import ASK_ADDITION, LIGHT_ADDITION, LISTEN_ADDITION
from app.depth import Depth
from app.knowledge_client import ResearchHit
from app.listening import Reaction, Slot
from app.safety.classifier import Level
from fakes import FakeChatModel, FakeClassifier, FakeKnowledge
from helpers import send, signup, start_part

ALL_SLOTS = [Slot.WHAT, Slot.FEEL, Slot.NEED]


def last_system_prompt(llm: FakeChatModel) -> str:
    return llm.calls[-1][0].content


def say(
    client: TestClient,
    classifier: FakeClassifier,
    part_id: str,
    text: str,
    *,
    depth: Depth = Depth.DEEP,
    needs_library: bool = True,
    slots: list[Slot] | None = None,
    reaction: Reaction = Reaction.NONE,
) -> dict:
    """One message, classified as given. Returns the reply's body."""
    classifier.answer(
        Level.NONE, depth, needs_library=needs_library, slots=slots or [], reaction=reaction
    )
    return send(client, part_id, text).json()


def research_card() -> ResearchHit:
    return ResearchHit(
        id=1,
        title="Synthetic card 1",
        url=None,
        evidence_level="high",
        chunk_text="Synthetic excerpt 1.",
        score=0.9,
    )


def test_a_deep_message_listens_and_searches_only_the_understanding_cards(
    client: TestClient,
    llm: FakeChatModel,
    classifier: FakeClassifier,
    knowledge: FakeKnowledge,
):
    # The break it would catch: a deep part that offers steps before it has heard the user, or that
    # searches every card, so a solution card reaches a message that is still being listened to.
    signup(client)
    knowledge.research = [research_card()]
    part_id = start_part(client)

    say(client, classifier, part_id, "Synthetic message about my week.", slots=[Slot.WHAT])

    assert LISTEN_ADDITION in last_system_prompt(llm)
    assert knowledge.search_types == [["understanding"]]


def test_a_light_part_never_listens(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    # The break it would catch: the listening text added to a light reply, which would make a
    # friendly chat into a therapy intake.
    signup(client)
    part_id = start_part(client)

    say(
        client,
        classifier,
        part_id,
        "Synthetic good morning.",
        depth=Depth.LIGHT,
        needs_library=False,
        slots=[Slot.WHAT],
    )

    prompt = last_system_prompt(llm)
    assert LIGHT_ADDITION in prompt
    assert LISTEN_ADDITION not in prompt
    assert ASK_ADDITION not in prompt


def test_all_three_slots_and_two_messages_are_ready_to_ask(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    # The break it would catch: asking after one message, before the user has said enough.
    signup(client)
    part_id = start_part(client)

    say(client, classifier, part_id, "Synthetic first message.", slots=ALL_SLOTS)
    assert LISTEN_ADDITION in last_system_prompt(llm)
    assert ASK_ADDITION not in last_system_prompt(llm)

    say(client, classifier, part_id, "Synthetic second message.")
    prompt = last_system_prompt(llm)
    assert ASK_ADDITION in prompt
    assert LISTEN_ADDITION not in prompt


def test_a_slot_still_missing_after_four_messages_is_named_in_the_focus(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    # The break it would catch: the focus question about the wrong slot, or one asked too early.
    signup(client)
    part_id = start_part(client)

    say(client, classifier, part_id, "Synthetic first message.", slots=[Slot.WHAT])
    say(client, classifier, part_id, "Synthetic second message.")
    say(client, classifier, part_id, "Synthetic third message.")
    assert "Still missing" not in last_system_prompt(llm)

    say(client, classifier, part_id, "Synthetic fourth message.")
    assert "Still missing: how they feel / what they need." in last_system_prompt(llm)


def test_asking_for_help_stops_the_listening_and_searches_every_card(
    client: TestClient,
    llm: FakeChatModel,
    classifier: FakeClassifier,
    knowledge: FakeKnowledge,
):
    # The break it would catch: a user who asks for a step still being listened to, or the step
    # search limited to the understanding cards, so no solution card can be found.
    signup(client)
    knowledge.research = [research_card()]
    part_id = start_part(client)

    say(
        client,
        classifier,
        part_id,
        "Synthetic message: what should I do?",
        reaction=Reaction.WANTS_HELP,
    )

    prompt = last_system_prompt(llm)
    assert LISTEN_ADDITION not in prompt
    assert ASK_ADDITION not in prompt
    assert knowledge.search_types == [None]


def test_a_new_part_starts_listening_again(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    # The break it would catch: a new part that carries on the old part's listening state, so it
    # is asked right away with nothing heard in it.
    signup(client)
    first = start_part(client)
    say(client, classifier, first, "Synthetic first message.", slots=ALL_SLOTS)
    say(client, classifier, first, "Synthetic second message.")
    assert ASK_ADDITION in last_system_prompt(llm)
    assert client.post(f"/parts/{first}/pause").status_code == 200

    second = start_part(client)
    say(client, classifier, second, "Synthetic message in a new part.")

    prompt = last_system_prompt(llm)
    assert LISTEN_ADDITION in prompt
    assert ASK_ADDITION not in prompt


def test_returning_to_light_starts_listening_again(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    # The break it would catch: a part that returns to heavy talk after a light spell and carries on
    # its old listening state, so it is asked at once instead of listening again.
    signup(client)
    part_id = start_part(client)
    say(client, classifier, part_id, "Synthetic first message.", slots=ALL_SLOTS)
    say(
        client,
        classifier,
        part_id,
        "Synthetic light message.",
        depth=Depth.LIGHT,
        needs_library=False,
    )
    say(
        client,
        classifier,
        part_id,
        "Synthetic light message again.",
        depth=Depth.LIGHT,
        needs_library=False,
    )

    say(client, classifier, part_id, "Synthetic heavy message, back to the heavy talk.")

    prompt = last_system_prompt(llm)
    assert LISTEN_ADDITION in prompt
    assert ASK_ADDITION not in prompt
