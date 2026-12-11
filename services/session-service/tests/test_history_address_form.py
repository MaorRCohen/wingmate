"""The history reply (a gentle check-in after earlier risk) asks in the user's own address form: a
plural user is never addressed in the feminine, and no other form's example reaches the prompt.
Synthetic persona "Noa" only."""

import pytest
from fastapi.testclient import TestClient

from app.agent.prompts import CHECK_IN_EXAMPLES, gentle_addition
from app.safety.classifier import Level
from fakes import FakeChatModel, FakeClassifier
from helpers import send, signup, start_part

HISTORY_MESSAGE = "I used to hurt myself, years ago."


@pytest.mark.parametrize("address_form", sorted(CHECK_IN_EXAMPLES))
def test_the_history_check_in_asks_in_the_users_address_form(
    client: TestClient,
    llm: FakeChatModel,
    classifier: FakeClassifier,
    address_form: str,
):
    signup(client, address_form=address_form)
    part_id = start_part(client)
    classifier.answer(Level.HISTORY)

    send(client, part_id, HISTORY_MESSAGE)

    system = llm.calls[-1][0].content
    own_example = CHECK_IN_EXAMPLES[address_form]
    other_examples = {text for form, text in CHECK_IN_EXAMPLES.items() if form != address_form}
    assert own_example in system
    assert not any(example in system for example in other_examples)


def test_a_plural_user_is_not_asked_in_the_feminine():
    addition = gentle_addition("p")

    assert "אתם מרגישים" in addition
    assert "את מרגישה" not in addition


def test_each_address_form_has_its_own_check_in_question():
    additions = {gentle_addition(form) for form in CHECK_IN_EXAMPLES}

    assert len(additions) == len(CHECK_IN_EXAMPLES)
