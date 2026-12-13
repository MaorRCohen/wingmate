"""Curious openings: the first three replies of every part, light or deep, ask one open question in
the user's own words. The reply after them follows the usual rules, and a safety stop is unchanged.

The model and the classifier are fakes; the graph, the prompt and the thread are real. The prompt
tests need no database. Synthetic data only (persona "Noa").
"""

from fastapi.testclient import TestClient

from app.agent.prompts import (
    LIGHT_ADDITION,
    OPENING_ADDITION,
    OPENING_REPLIES,
    system_prompt,
    voice_block,
)
from app.depth import Depth
from app.safety.classifier import Level
from app.safety.texts import STOP_TEXT
from fakes import FakeChatModel, FakeClassifier
from helpers import send, signup, start_part


def prompt_of(llm: FakeChatModel, call: int) -> str:
    return llm.calls[call][0].content


def test_the_first_three_replies_of_a_deep_part_open_with_curious_listening(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    # The break it would catch: a deep part that jumps into its depth rules before it has heard the
    # user, with no opening question.
    signup(client)
    part_id = start_part(client)
    classifier.answer(Level.NONE, Depth.DEEP)

    for number in range(OPENING_REPLIES):
        send(client, part_id, f"Synthetic message {number}.")

    for call in range(OPENING_REPLIES):
        assert OPENING_ADDITION in prompt_of(llm, call)


def test_the_first_three_replies_of_a_light_part_open_with_curious_listening(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    # The break it would catch: only deep parts opening curiously; a light part starts flat.
    signup(client)
    part_id = start_part(client)
    classifier.answer(Level.NONE, Depth.LIGHT, needs_library=False)

    send(client, part_id, "Synthetic small talk.")

    assert OPENING_ADDITION in prompt_of(llm, 0)
    assert LIGHT_ADDITION in prompt_of(llm, 0)


def test_the_fourth_reply_of_a_part_has_no_opening_and_follows_the_usual_rules(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    # The break it would catch: the opening staying on forever, so every reply asks a question.
    signup(client)
    part_id = start_part(client)
    classifier.answer(Level.NONE, Depth.DEEP)

    for number in range(OPENING_REPLIES + 1):
        send(client, part_id, f"Synthetic message {number}.")

    assert OPENING_ADDITION not in prompt_of(llm, OPENING_REPLIES)
    assert prompt_of(llm, OPENING_REPLIES).split("\n\n")[-1] == voice_block("p")


def test_a_new_part_opens_again_and_does_not_count_the_earlier_parts_replies(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    # The break it would catch: the first part's replies counted against the next part, so a new
    # part never gets its curious opening. The parts of one week share a thread, so this is real.
    signup(client)
    classifier.answer(Level.NONE, Depth.DEEP)
    first = start_part(client)
    for number in range(OPENING_REPLIES + 1):
        send(client, first, f"Synthetic message {number}.")
    assert client.post(f"/parts/{first}/pause").status_code == 200

    second = start_part(client)
    send(client, second, "Synthetic message in the second part.")

    assert OPENING_ADDITION in prompt_of(llm, OPENING_REPLIES + 1)


def test_a_safety_stop_in_an_opening_reply_is_still_the_stop_text(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    # The break it would catch: an opening reply that replaces or softens the distress protocol.
    signup(client)
    part_id = start_part(client)
    classifier.answer(Level.IMMINENT)

    response = send(client, part_id, "Synthetic message that triggers the stop.")

    assert response.json() == {"type": "stop", "text": STOP_TEXT}
    assert llm.calls == []


# --- the prompt on its own (no database) ------------------------------------------------------


def test_the_opening_is_in_the_prompt_only_when_asked_for():
    assert OPENING_ADDITION in system_prompt(
        depth=Depth.DEEP, gentle=False, sources=[], opening_reply=True
    )
    assert OPENING_ADDITION not in system_prompt(depth=Depth.DEEP, gentle=False, sources=[])


def test_the_opening_comes_before_the_voice_block_which_stays_last():
    prompt = system_prompt(depth=Depth.DEEP, gentle=False, sources=[], opening_reply=True)

    assert prompt.index(OPENING_ADDITION) < prompt.index(voice_block("p"))
    assert prompt.split("\n\n")[-1] == voice_block("p")


def test_the_opening_says_not_to_interpret_and_not_to_advise_yet():
    # The break it would catch: the opening drifting into assumed feelings, advice or sources.
    assert "Do not interpret" in OPENING_ADDITION
    assert "No advice, no steps and no sources yet" in OPENING_ADDITION


def test_the_opening_starts_with_a_warm_reaction_then_a_question():
    # The break it would catch: the opening going back to a flat question with no warmth first.
    assert "one short, warm reaction to what the user said" in OPENING_ADDITION
    assert "Then ask one short, open question" in OPENING_ADDITION


def test_the_opening_no_longer_bans_empathy_lines():
    # The break it would catch: the old ban on empathy lines coming back and cooling the replies.
    assert "no stock empathy" not in OPENING_ADDITION
    assert "that sounds hard" not in OPENING_ADDITION


def test_the_opening_keeps_its_length_and_its_no_closing_rules():
    # The break it would catch: a long opening, or a P.S. or sign-off added to it.
    assert "one to three short sentences" in OPENING_ADDITION
    assert "with no P.S. and no closing formula" in OPENING_ADDITION


def test_the_opening_hands_a_plain_greeting_to_the_greeting_rule():
    # The break it would catch: the opening's question about what happened answering a plain hello.
    assert "If the user only greets you" in OPENING_ADDITION
