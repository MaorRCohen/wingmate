"""Add or replace: a new fact replaces a same-kind memory it nearly repeats. Synthetic data only.

This module sets the replace threshold to 0.5, so the boundary can be tested with vectors whose
similarity is exactly 0.5 (four equal parts of a unit vector against one axis).
"""

import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.settings import Settings
from fakes import FakeEmbeddings
from helpers import TEST_JWT_SECRET, FakeClock, signup

WRITE_PATH = "/internal/users/{user_id}/memories"
THRESHOLD = 0.5


@pytest.fixture
def settings() -> Settings:
    return Settings(jwt_secret=TEST_JWT_SECRET, memory_replace_similarity=THRESHOLD)


def write(client: TestClient, user_id: str, internal: dict, *facts: tuple[str, str]) -> None:
    body = {
        "facts": [
            {"kind": kind, "text": text, "source_part_id": str(uuid.uuid4())}
            for kind, text in facts
        ]
    }
    response = client.post(WRITE_PATH.format(user_id=user_id), json=body, headers=internal)
    assert response.status_code == 204, response.text


def memories(client: TestClient) -> list[dict]:
    return client.get("/memories").json()


# Unit vectors with cosine similarity exactly 0.5 and 0.25 to the axis [1, 0, 0, ...], which is
# what the first text in each test is given. Exact binary fractions, so the boundary is not fuzzy.
AT_THRESHOLD = [0.5, 0.5, 0.5, 0.5]
JUST_BELOW = [0.25] * 16


def test_a_fact_at_the_threshold_replaces_the_memory_and_keeps_its_key(
    client: TestClient,
    internal: dict,
    embeddings: FakeEmbeddings,
    clock: FakeClock,
):
    user = signup(client).json()
    embeddings.vectors["Noa likes tea"] = [1.0]
    embeddings.vectors["Noa enjoys tea"] = AT_THRESHOLD
    write(client, user["id"], internal, ("preference", "Noa likes tea"))
    (before,) = memories(client)
    clock.advance(timedelta(days=2))

    write(client, user["id"], internal, ("preference", "Noa enjoys tea"))

    (after,) = memories(client)
    assert after["key"] == before["key"]
    assert after["text"] == "Noa enjoys tea"
    assert after["created_at"] == before["created_at"]
    assert after["updated_at"] > before["updated_at"]
    assert after["source"] == "from a conversation"


def test_a_fact_just_below_the_threshold_is_added(
    client: TestClient,
    internal: dict,
    embeddings: FakeEmbeddings,
):
    user = signup(client).json()
    embeddings.vectors["Noa likes tea"] = [1.0]
    embeddings.vectors["Noa likes coffee"] = JUST_BELOW
    write(client, user["id"], internal, ("preference", "Noa likes tea"))

    write(client, user["id"], internal, ("preference", "Noa likes coffee"))

    assert sorted(m["text"] for m in memories(client)) == ["Noa likes coffee", "Noa likes tea"]


def test_a_fact_of_another_kind_is_added_even_when_the_text_is_the_same(
    client: TestClient,
    internal: dict,
    embeddings: FakeEmbeddings,
):
    user = signup(client).json()
    embeddings.vectors["Noa likes tea"] = [1.0]
    write(client, user["id"], internal, ("preference", "Noa likes tea"))

    write(client, user["id"], internal, ("goal", "Noa likes tea"))

    assert sorted(m["kind"] for m in memories(client)) == ["goal", "preference"]


def test_a_repeat_of_the_same_text_replaces_the_same_kind(
    client: TestClient,
    internal: dict,
):
    user = signup(client).json()
    write(client, user["id"], internal, ("feeling", "Noa feels alone on Sundays"))

    write(client, user["id"], internal, ("feeling", "Noa feels alone on Sundays"))

    assert [m["text"] for m in memories(client)] == ["Noa feels alone on Sundays"]
