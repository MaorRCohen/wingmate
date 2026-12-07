"""Memories in the chat: recalled, cited with their date, and kept out when they do not fit.

The memory store is real (Postgres); the embedding model is a fake that gives exact vectors where
a test needs an exact similarity. Synthetic data only (persona "Noa").
"""

import math
import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import Citation
from fakes import FakeChatModel, FakeEmbeddings
from helpers import FakeClock, send, signup, start_part, week_id_of_part

WRITE_PATH = "/internal/users/{user_id}/memories"
SISTER = "Noa's sister lives in Haifa"
MISS_SISTER = "I miss my sister"
HALF = [0.5, 0.5, 0.5, 0.5]  # cosine 0.5 to a memory on the first axis: above the 0.3 threshold
QUARTER = [0.25] * 16  # cosine 0.25: below the threshold
TODAY = "2026-12-03"  # the fake clock's day, in Israel too


def system_prompt(llm: FakeChatModel, call: int = 0) -> str:
    return llm.calls[call][0].content


def write(client: TestClient, user_id: str, internal: dict, *facts: tuple[str, str]) -> None:
    body = {
        "facts": [
            {"kind": kind, "text": text, "source_part_id": str(uuid.uuid4())}
            for kind, text in facts
        ]
    }
    response = client.post(WRITE_PATH.format(user_id=user_id), json=body, headers=internal)
    assert response.status_code == 204, response.text


def citations_of(client: TestClient, part_id: str) -> list[Citation]:
    with Session(client.app.state.engine) as session:
        return list(session.scalars(select(Citation).where(Citation.part_id == part_id)))


def test_a_remembered_fact_is_offered_cited_with_its_date_and_kept_in_the_history(
    client: TestClient,
    internal: dict,
    llm: FakeChatModel,
    embeddings: FakeEmbeddings,
):
    user = signup(client).json()
    embeddings.vectors[SISTER] = [1.0]
    embeddings.vectors[MISS_SISTER] = HALF
    write(client, user["id"], internal, ("fact", SISTER))
    part_id = start_part(client)
    llm.drafts = [
        {"text": "You mentioned your sister in Haifa [M1].", "cited_ids": ["M1"]},
    ]

    body = send(client, part_id, MISS_SISTER).json()

    assert "[M1]" in system_prompt(llm)
    assert SISTER in system_prompt(llm)
    # The marker is not shown: the memory is cited by id in cited_ids (see test_memory_references).
    assert body["text"] == "You mentioned your sister in Haifa."
    assert body["citations"] == [{"id": "M1", "kind": "memory", "text": SISTER, "date": TODAY}]
    (saved,) = citations_of(client, part_id)
    assert saved.kind == "memory"
    assert saved.memory_key == client.get("/memories").json()[0]["key"]

    week_id = week_id_of_part(client, part_id)
    history = client.get(f"/history/weeks/{week_id}").json()["messages"]
    assert history[1]["citations"] == body["citations"]


def test_an_edited_memory_is_found_by_its_new_text_and_cited_with_the_edit_date(
    client: TestClient,
    internal: dict,
    llm: FakeChatModel,
    clock: FakeClock,
):
    user = signup(client).json()
    write(client, user["id"], internal, ("fact", "Noa lives in Haifa"))
    (memory,) = client.get("/memories").json()
    clock.advance(timedelta(days=5))
    client.patch(f"/memories/{memory['key']}", json={"text": "Noa moved to Eilat"})
    part_id = start_part(client)
    llm.drafts = [{"text": "You moved to Eilat [M1].", "cited_ids": ["M1"]}]

    body = send(client, part_id, "Noa moved to Eilat").json()

    assert "Noa moved to Eilat" in system_prompt(llm)
    assert body["citations"] == [
        {"id": "M1", "kind": "memory", "text": "Noa moved to Eilat", "date": "2026-12-08"}
    ]


def test_a_memory_below_the_relevance_threshold_is_neither_offered_nor_cited(
    client: TestClient,
    internal: dict,
    llm: FakeChatModel,
    embeddings: FakeEmbeddings,
):
    user = signup(client).json()
    embeddings.vectors[SISTER] = [1.0]
    embeddings.vectors[MISS_SISTER] = QUARTER
    write(client, user["id"], internal, ("fact", SISTER))
    part_id = start_part(client)

    body = send(client, part_id, MISS_SISTER).json()

    assert SISTER not in system_prompt(llm)
    assert "[M1]" not in system_prompt(llm)
    assert body["citations"] == []


def test_only_the_five_nearest_memories_are_offered(
    client: TestClient,
    internal: dict,
    llm: FakeChatModel,
    embeddings: FakeEmbeddings,
):
    user = signup(client).json()
    similarities = [0.9, 0.8, 0.7, 0.6, 0.5, 0.4]  # all above the threshold, most similar first
    embeddings.vectors[MISS_SISTER] = [1.0]
    facts = []
    for number, similarity in enumerate(similarities, start=1):
        # Each memory points along its own axis, so no two memories are near-repeats of each other.
        vector = [0.0] * 1024
        vector[0] = similarity
        vector[number] = math.sqrt(1 - similarity * similarity)
        text = f"Noa memory number {number}"
        embeddings.vectors[text] = vector
        facts.append(("fact", text))
    write(client, user["id"], internal, *facts)
    part_id = start_part(client)

    send(client, part_id, MISS_SISTER)

    prompt = system_prompt(llm)
    assert "Noa memory number 5" in prompt
    assert "[M5]" in prompt
    assert "Noa memory number 6" not in prompt
    assert "[M6]" not in prompt


def test_a_failing_memory_store_still_gives_the_reply(
    client: TestClient,
    internal: dict,
    llm: FakeChatModel,
    embeddings: FakeEmbeddings,
):
    user = signup(client).json()
    embeddings.vectors[SISTER] = [1.0]
    embeddings.vectors[MISS_SISTER] = HALF
    write(client, user["id"], internal, ("fact", SISTER))
    part_id = start_part(client)
    embeddings.fail(RuntimeError("synthetic embedding outage"))

    response = send(client, part_id, MISS_SISTER)

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "reply"
    assert body["citations"] == []
    assert SISTER not in system_prompt(llm)
