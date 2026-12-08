"""The display name: optional at signup, editable and clearable in settings, shown in the app only.

The name is never sent to the persona, the safety classifier, the guardrail or knowledge-service:
the last test proves it by checking every model and service input of a real chat turn. Synthetic
data only (persona "Noa").
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import User
from fakes import FakeChatModel, FakeClassifier, FakeGuardrail, FakeKnowledge
from helpers import ERROR_FIELDS, NOA_EMAIL, assert_error_format, send, signup, start_part

PREFERENCES = "/me/preferences"
NOA_NAME = "נועה"


def stored_name(client: TestClient) -> str | None:
    with Session(client.app.state.engine) as session:
        return session.scalar(select(User.display_name).where(User.email == NOA_EMAIL))


def test_signup_without_a_name_returns_none(client: TestClient):
    response = signup(client)

    assert response.status_code == 201
    assert response.json()["display_name"] is None
    assert stored_name(client) is None


def test_signup_stores_the_name_stripped(client: TestClient):
    response = signup(client, display_name="  נועה  ")

    assert response.status_code == 201
    assert response.json()["display_name"] == NOA_NAME
    assert stored_name(client) == NOA_NAME


@pytest.mark.parametrize("name", ["", "   "])
def test_a_blank_name_is_refused_at_signup(client: TestClient, name: str):
    response = signup(client, display_name=name)

    assert response.status_code == 422
    assert_error_format(response.json())
    assert client.get("/me").status_code == 401  # nothing was created, nobody is signed in


def test_a_name_of_41_characters_is_refused_and_40_is_accepted(client: TestClient):
    assert signup(client, display_name="א" * 41).status_code == 422
    assert signup(client, display_name="א" * 40).status_code == 201


def test_a_name_is_saved_from_settings_and_returned_in_me(client: TestClient):
    signup(client)

    response = client.patch(PREFERENCES, json={"display_name": "  נועה  "})

    assert response.status_code == 200
    assert response.json()["display_name"] == NOA_NAME
    assert client.get("/me").json()["display_name"] == NOA_NAME


def test_null_clears_the_name(client: TestClient):
    signup(client, display_name=NOA_NAME)

    response = client.patch(PREFERENCES, json={"display_name": None})

    assert response.status_code == 200
    assert response.json()["display_name"] is None
    assert stored_name(client) is None


@pytest.mark.parametrize("name", ["", "   ", "א" * 41])
def test_a_blank_or_too_long_name_from_settings_is_refused_and_changes_nothing(
    client: TestClient, name: str
):
    signup(client, display_name=NOA_NAME)

    response = client.patch(PREFERENCES, json={"display_name": name, "theme": "sky_glass"})

    assert response.status_code == 422
    assert set(response.json()["error"]) == ERROR_FIELDS
    assert stored_name(client) == NOA_NAME
    assert client.get("/me").json()["theme"] == "aurora"


def test_the_name_never_reaches_the_persona_the_classifier_the_guardrail_or_knowledge(
    client: TestClient,
    llm: FakeChatModel,
    classifier: FakeClassifier,
    guardrail: FakeGuardrail,
    knowledge: FakeKnowledge,
):
    signup(client, display_name=NOA_NAME)
    part_id = start_part(client)

    assert send(client, part_id, "I had a long day at work.").status_code == 200

    # Every text that left the service for a model or another service during the turn.
    sent: list[str] = []
    for messages in llm.calls:
        sent.extend(str(message.content) for message in messages)
    sent.extend(message for message, _context in classifier.calls)
    sent.extend(text for _source, text in guardrail.calls)
    sent.extend(query for query, _k, _user_id in knowledge.searches)
    assert sent, "the chat turn sent nothing to check"
    assert all(NOA_NAME not in text for text in sent)
