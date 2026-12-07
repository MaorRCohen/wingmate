"""The address form in the chat: the reply is written in the form the user chose, the answers read
for the prompt come in that form too, and a change in settings applies from the next message.
Synthetic data only (persona "Noa").
"""

import pytest
from fastapi.testclient import TestClient

from app.agent.prompts import ADDRESS_LINES
from fakes import FakeChatModel, FakeKnowledge
from helpers import send, signup, start_part


def system_prompt(llm: FakeChatModel, call: int = 0) -> str:
    return llm.calls[call][0].content


@pytest.mark.parametrize("form", ["m", "f", "p"])
def test_the_reply_is_written_in_the_form_the_user_chose(
    client: TestClient, llm: FakeChatModel, knowledge: FakeKnowledge, form: str
):
    signup(client, address_form=form)
    part_id = start_part(client)

    assert send(client, part_id, "I had a long day.").status_code == 200

    assert ADDRESS_LINES[form] in system_prompt(llm)
    assert knowledge.answer_forms == [form]  # the answers are read in the same form


def test_a_change_in_settings_applies_from_the_next_message(
    client: TestClient, llm: FakeChatModel, knowledge: FakeKnowledge
):
    signup(client)  # the default: the polite plural
    part_id = start_part(client)
    send(client, part_id, "I had a long day.")

    assert client.patch("/me/preferences", json={"address_form": "m"}).status_code == 200
    send(client, part_id, "It was better after lunch.")

    assert ADDRESS_LINES["p"] in system_prompt(llm, call=0)
    assert ADDRESS_LINES["m"] in system_prompt(llm, call=1)
    assert knowledge.answer_forms == ["p", "m"]
