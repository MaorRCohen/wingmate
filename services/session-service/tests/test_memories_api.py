"""What I Know About You (FR10): list, edit and delete one's own memories. Synthetic data only."""

import uuid
from datetime import timedelta

from fastapi.testclient import TestClient

from fakes import FakeEmbeddings
from helpers import (
    NOA_EMAIL,
    NOA_PASSWORD,
    NOA_SECOND_EMAIL,
    FakeClock,
    assert_error_format,
    signup,
)

WRITE_PATH = "/internal/users/{user_id}/memories"


def write(client: TestClient, user_id: str, internal: dict, *facts: tuple[str, str]) -> None:
    body = {
        "facts": [
            {"kind": kind, "text": text, "source_part_id": str(uuid.uuid4())}
            for kind, text in facts
        ]
    }
    response = client.post(WRITE_PATH.format(user_id=user_id), json=body, headers=internal)
    assert response.status_code == 204, response.text


def sign_in(client: TestClient, email: str = NOA_EMAIL) -> None:
    response = client.post("/auth/login", json={"email": email, "password": NOA_PASSWORD})
    assert response.status_code == 200, response.text


def test_memories_are_listed_newest_first(client: TestClient, internal: dict, clock: FakeClock):
    user = signup(client).json()
    write(client, user["id"], internal, ("fact", "Noa works nights"))
    clock.advance(timedelta(hours=1))
    write(client, user["id"], internal, ("goal", "Noa wants a weekly walk"))

    assert [m["text"] for m in client.get("/memories").json()] == [
        "Noa wants a weekly walk",
        "Noa works nights",
    ]


def test_each_memory_shows_its_kind_text_source_and_dates(
    client: TestClient, internal: dict, clock: FakeClock
):
    user = signup(client).json()
    write(client, user["id"], internal, ("feeling", "Noa feels lonely after work"))

    (memory,) = client.get("/memories").json()

    assert set(memory) == {"key", "kind", "text", "source", "created_at", "updated_at"}
    assert memory["kind"] == "feeling"
    assert memory["text"] == "Noa feels lonely after work"
    assert memory["source"] == "from a conversation"
    assert memory["created_at"] == memory["updated_at"]


def test_an_edit_changes_the_text_marks_the_source_and_moves_it_to_the_top(
    client: TestClient, internal: dict, clock: FakeClock
):
    user = signup(client).json()
    write(client, user["id"], internal, ("fact", "Noa lives in Haifa"))
    clock.advance(timedelta(hours=1))
    write(client, user["id"], internal, ("goal", "Noa wants a weekly walk"))
    (haifa,) = [m for m in client.get("/memories").json() if "Haifa" in m["text"]]
    clock.advance(timedelta(hours=1))

    response = client.patch(f"/memories/{haifa['key']}", json={"text": "Noa moved to Eilat"})

    assert response.status_code == 200
    edited = response.json()
    assert edited["key"] == haifa["key"]
    assert edited["text"] == "Noa moved to Eilat"
    assert edited["source"] == "edited by you"
    assert edited["created_at"] == haifa["created_at"]
    assert edited["updated_at"] > haifa["updated_at"]
    assert client.get("/memories").json()[0]["key"] == haifa["key"]


def test_an_edit_is_embedded_again(client: TestClient, internal: dict, embeddings: FakeEmbeddings):
    user = signup(client).json()
    write(client, user["id"], internal, ("fact", "Noa lives in Haifa"))
    (memory,) = client.get("/memories").json()
    embeddings.vectors["Noa moved to Eilat"] = [1.0]

    client.patch(f"/memories/{memory['key']}", json={"text": "Noa moved to Eilat"})

    found = client.app.state.memories.search(uuid.UUID(user["id"]), "Noa moved to Eilat", 1)
    assert [m.key for m in found] == [memory["key"]]
    assert found[0].score == 1.0


def test_a_delete_removes_the_memory(client: TestClient, internal: dict):
    user = signup(client).json()
    write(client, user["id"], internal, ("preference", "Noa likes tea"))
    (memory,) = client.get("/memories").json()

    response = client.delete(f"/memories/{memory['key']}")

    assert response.status_code == 204
    assert client.get("/memories").json() == []


def test_a_missing_key_is_not_found(client: TestClient, internal: dict):
    signup(client)
    key = uuid.uuid4().hex

    patched = client.patch(f"/memories/{key}", json={"text": "Noa likes tea"})
    deleted = client.delete(f"/memories/{key}")

    assert patched.status_code == 404
    assert_error_format(patched.json())
    assert deleted.status_code == 404
    assert_error_format(deleted.json())


def test_an_empty_edit_is_a_validation_error(client: TestClient, internal: dict):
    user = signup(client).json()
    write(client, user["id"], internal, ("preference", "Noa likes tea"))
    (memory,) = client.get("/memories").json()

    response = client.patch(f"/memories/{memory['key']}", json={"text": "   "})

    assert response.status_code == 422
    assert_error_format(response.json())
    assert client.get("/memories").json()[0]["text"] == "Noa likes tea"


def test_the_memory_routes_need_a_session(client: TestClient):
    assert client.get("/memories").status_code == 401
    assert client.patch(f"/memories/{uuid.uuid4().hex}", json={"text": "x"}).status_code == 401
    assert client.delete(f"/memories/{uuid.uuid4().hex}").status_code == 401


def test_another_users_memory_cannot_be_seen_edited_or_deleted(client: TestClient, internal: dict):
    owner = signup(client).json()
    write(client, owner["id"], internal, ("fact", "Noa lives in Haifa"))
    (memory,) = client.get("/memories").json()
    other = signup(client, email=NOA_SECOND_EMAIL).json()  # now signed in as the other user
    assert other["id"] != owner["id"]

    assert client.get("/memories").json() == []
    assert client.patch(f"/memories/{memory['key']}", json={"text": "changed"}).status_code == 404
    assert client.delete(f"/memories/{memory['key']}").status_code == 404

    sign_in(client, NOA_EMAIL)
    (still_there,) = client.get("/memories").json()
    assert still_there == memory


def test_an_edit_answers_503_when_the_memory_store_fails(
    client: TestClient, internal: dict, embeddings: FakeEmbeddings
):
    user = signup(client).json()
    write(client, user["id"], internal, ("fact", "Noa lives in Haifa"))
    (memory,) = client.get("/memories").json()
    embeddings.fail(RuntimeError("synthetic embedding outage"))

    response = client.patch(f"/memories/{memory['key']}", json={"text": "Noa moved to Eilat"})

    assert response.status_code == 503
    assert_error_format(response.json())
    assert client.get("/memories").json()[0]["text"] == "Noa lives in Haifa"
