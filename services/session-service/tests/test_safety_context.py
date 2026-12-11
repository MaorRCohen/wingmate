"""The classifier's context: the user's own earlier messages of the week, built the way the chat
builds it. The unit tests are pure functions; the last test runs the chat with a fake classifier
that records the context it was given. No Bedrock. Synthetic data only (Noa).
"""

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

from app.agent.graph import classifier_context
from app.guardrail import BLOCKED_INPUT_TEXT, OFF_LIMITS_TEXT, prompt_attack_text
from app.safety.classifier import Level, Turn
from app.safety.texts import HELP_THANKS, STOP_TEXT
from fakes import FakeChatModel, FakeClassifier
from helpers import check_in, send, signup, start_part

WINDOW = 6


PROMPT_ATTACK_TEXT = prompt_attack_text("p")  # the default address form, the plural


def test_the_context_keeps_the_users_own_turns_in_order_and_drops_the_assistant_replies():
    # The break it would catch: an assistant reply, or the stop text, read as the user's words.
    earlier = [
        HumanMessage(content="first"),
        AIMessage(content="a reply"),
        HumanMessage(content="second"),
        AIMessage(content=STOP_TEXT),
    ]

    assert classifier_context(earlier, WINDOW) == [Turn("user", "first"), Turn("user", "second")]


def test_the_window_counts_user_turns_and_keeps_the_newest_ones():
    # The break it would catch: the window counted every message, so the replies used up the turns.
    earlier = []
    for number in range(1, 5):
        earlier += [HumanMessage(content=f"turn {number}"), AIMessage(content=f"reply {number}")]

    assert classifier_context(earlier, 2) == [Turn("user", "turn 3"), Turn("user", "turn 4")]


def test_a_window_of_zero_gives_no_context():
    # The break it would catch: a zero window sliced as [-0:], which keeps every turn.
    assert classifier_context([HumanMessage(content="first")], 0) == []


def test_the_app_texts_are_never_context():
    # The break it would catch: the blocked-input placeholder read as the user's words, or an app
    # text (stop, help thanks, a guardrail text) that the thread holds as an assistant reply.
    earlier = [
        HumanMessage(content=BLOCKED_INPUT_TEXT),
        AIMessage(content=STOP_TEXT),
        AIMessage(content=HELP_THANKS),
        AIMessage(content=PROMPT_ATTACK_TEXT),
        AIMessage(content=OFF_LIMITS_TEXT),
        HumanMessage(content="kept"),
    ]

    assert classifier_context(earlier, WINDOW) == [Turn("user", "kept")]


def test_the_context_is_only_the_earlier_messages_the_judged_one_is_not_in_it():
    # The break it would catch: the message being judged also in the background, so it is read
    # twice. The chat passes the thread without its last message, as the safety node splits it.
    thread = [
        HumanMessage(content="earlier"),
        AIMessage(content=STOP_TEXT),
        HumanMessage(content="now"),
    ]
    *earlier, _current = thread

    assert classifier_context(earlier, WINDOW) == [Turn("user", "earlier")]


def test_the_classifier_sees_only_the_users_own_words_of_the_week(
    client: TestClient, llm: FakeChatModel, classifier: FakeClassifier
):
    # The break it would catch: the chat sending its own stop text back to the classifier, which
    # then repeats the stop for a mild message.
    signup(client)
    part_id = start_part(client)
    classifier.answer(Level.CURRENT)
    send(client, part_id, "I feel like I want to disappear.")
    assert check_in(client, part_id, 7).status_code == 200
    classifier.answer(Level.NONE)
    send(client, part_id, "Feeling a bit off today.")
    classifier.answer(Level.HISTORY)

    send(client, part_id, "Still a bit off.")

    _message, context = classifier.calls[-1]
    assert [(turn.role, turn.text) for turn in context] == [
        ("user", "I feel like I want to disappear."),
        ("user", "Feeling a bit off today."),
    ]
