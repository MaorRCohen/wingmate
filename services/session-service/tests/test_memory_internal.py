"""The internal write that insight-service uses for facts. Synthetic data only (persona "Noa")."""

import uuid

from fastapi.testclient import TestClient

from fakes import FakeEmbeddings
from helpers import assert_error_format, signup

WRITE_PATH = "/internal/users/{user_id}/memories"


def fact(text: str, kind: str = "fact") -> dict:
    return {"kind": kind, "text": text, "source_part_id": str(uuid.uuid4())}


def test_a_write_without_the_token_is_not_found(client: TestClient, internal: dict):
    user = signup(client).json()

    response = client.post(
        WRITE_PATH.format(user_id=user["id"]), json={"facts": [fact("Noa likes tea")]}
    )

    assert response.status_code == 404
    assert_error_format(response.json())
    assert client.get("/memories").json() == []


def test_a_write_with_a_wrong_token_is_not_found(client: TestClient, internal: dict):
    user = signup(client).json()

    response = client.post(
        WRITE_PATH.format(user_id=user["id"]),
        json={"facts": [fact("Noa likes tea")]},
        headers={"X-Internal-Token": "not-the-token"},
    )

    assert response.status_code == 404
    assert client.get("/memories").json() == []


def test_a_write_for_an_unknown_user_is_not_found(client: TestClient, internal: dict):
    response = client.post(
        WRITE_PATH.format(user_id=uuid.uuid4()),
        json={"facts": [fact("Noa likes tea")]},
        headers=internal,
    )

    assert response.status_code == 404
    assert_error_format(response.json())


def test_written_facts_are_stored_for_that_user_with_their_source(
    client: TestClient, internal: dict
):
    user = signup(client).json()

    response = client.post(
        WRITE_PATH.format(user_id=user["id"]),
        json={
            "facts": [
                fact("Noa likes tea", kind="preference"),
                fact("Noa wants to join a choir", kind="goal"),
            ]
        },
        headers=internal,
    )

    assert response.status_code == 204
    memories = client.get("/memories").json()
    assert sorted((m["kind"], m["text"], m["source"]) for m in memories) == [
        ("goal", "Noa wants to join a choir", "from a conversation"),
        ("preference", "Noa likes tea", "from a conversation"),
    ]


def test_a_fact_the_user_wrote_is_stored_as_from_you(client: TestClient, internal: dict):
    user = signup(client).json()
    own_tip = {**fact("Noa's own tip: a walk with a friend", kind="fact"), "source": "user"}

    response = client.post(
        WRITE_PATH.format(user_id=user["id"]), json={"facts": [own_tip]}, headers=internal
    )

    assert response.status_code == 204
    memories = client.get("/memories").json()
    assert [m["source"] for m in memories] == ["from you"]


def test_an_unknown_source_is_a_validation_error(client: TestClient, internal: dict):
    user = signup(client).json()
    bad = {**fact("Noa likes tea", kind="preference"), "source": "a stranger"}

    response = client.post(
        WRITE_PATH.format(user_id=user["id"]), json={"facts": [bad]}, headers=internal
    )

    assert response.status_code == 422
    assert client.get("/memories").json() == []


def test_a_fact_with_an_unknown_kind_is_a_validation_error(client: TestClient, internal: dict):
    user = signup(client).json()

    response = client.post(
        WRITE_PATH.format(user_id=user["id"]),
        json={"facts": [fact("Noa likes tea", kind="rumour")]},
        headers=internal,
    )

    assert response.status_code == 422
    assert_error_format(response.json())


def test_a_write_answers_503_when_the_embedding_model_fails(
    client: TestClient, internal: dict, embeddings: FakeEmbeddings
):
    user = signup(client).json()
    embeddings.fail(RuntimeError("synthetic embedding outage"))

    response = client.post(
        WRITE_PATH.format(user_id=user["id"]),
        json={"facts": [fact("Noa likes tea")]},
        headers=internal,
    )

    assert response.status_code == 503
    assert_error_format(response.json())
