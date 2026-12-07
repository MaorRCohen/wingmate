"""A memory in a reply: referred to in words, never with its [M#] marker in the text, and still
cited by id. The server removes a marker that slips through, from the reply and from the history.
The memory store is real (Postgres); the embedding model is a fake. Synthetic data only (persona
"Noa").
"""

import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.verify import strip_memory_markers
from app.db import Citation
from fakes import FakeChatModel, FakeEmbeddings
from helpers import NOW, send, signup, start_part, week_id_of_part

WRITE_PATH = "/internal/users/{user_id}/memories"
SISTER = "Noa's sister lives in Haifa"
MISS_SISTER = "I miss my sister"
HALF = [0.5, 0.5, 0.5, 0.5]  # cosine 0.5 to a memory on the first axis: above the 0.3 threshold
TODAY = "2026-12-03"  # the fake clock's day, in Israel too


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("You mentioned your sister in Haifa [M1].", "You mentioned your sister in Haifa."),
        ("text [M1].", "text."),
        ("[M1] You mentioned your sister.", "You mentioned your sister."),
        ("Your sister [M1] and your friend [M2], both.", "Your sister and your friend, both."),
        ("כמו שסיפרת לי [M1], אחותך גרה בחיפה.", "כמו שסיפרת לי, אחותך גרה בחיפה."),
        ("First line.\n\nSecond line [M3].", "First line.\n\nSecond line."),
        ("Studies show it helps [R1].", "Studies show it helps [R1]."),  # research keeps its marker
        ("Nothing to remove here.", "Nothing to remove here."),
    ],
)
def test_memory_markers_are_removed_and_nothing_else_in_the_text_changes(text: str, expected: str):
    assert strip_memory_markers(text) == expected


def write(client: TestClient, user_id: str, internal: dict, text: str) -> None:
    body = {
        "facts": [{"kind": "fact", "text": text, "source_part_id": str(uuid.uuid4())}],
    }
    response = client.post(WRITE_PATH.format(user_id=user_id), json=body, headers=internal)
    assert response.status_code == 204, response.text


def remembered_sister(
    client: TestClient, internal: dict, embeddings: FakeEmbeddings
) -> tuple[str, str]:
    """Noa signed in, with the sister memory offered for the message MISS_SISTER."""
    user = signup(client).json()
    embeddings.vectors[SISTER] = [1.0]
    embeddings.vectors[MISS_SISTER] = HALF
    write(client, user["id"], internal, SISTER)
    return user["id"], start_part(client)


def test_a_marker_in_the_reply_is_removed_but_the_memory_stays_cited(
    client: TestClient, internal: dict, llm: FakeChatModel, embeddings: FakeEmbeddings
):
    _, part_id = remembered_sister(client, internal, embeddings)
    llm.drafts = [{"text": "You mentioned your sister in Haifa [M1].", "cited_ids": ["M1"]}]

    body = send(client, part_id, MISS_SISTER).json()

    assert body["text"] == "You mentioned your sister in Haifa."
    assert body["citations"] == [{"id": "M1", "kind": "memory", "text": SISTER, "date": TODAY}]
    (saved,) = citations_of(client, part_id)
    assert saved.kind == "memory"


def test_a_memory_named_in_words_is_cited_by_id_and_its_text_is_kept_as_written(
    client: TestClient, internal: dict, llm: FakeChatModel, embeddings: FakeEmbeddings
):
    _, part_id = remembered_sister(client, internal, embeddings)
    words = "כמו שסיפרת לי, אחותך גרה בחיפה."
    llm.drafts = [{"text": words, "cited_ids": ["M1"]}]

    body = send(client, part_id, MISS_SISTER).json()

    assert body["text"] == words
    assert [citation["id"] for citation in body["citations"]] == ["M1"]


def test_the_stored_history_has_no_marker_either(
    client: TestClient, internal: dict, llm: FakeChatModel, embeddings: FakeEmbeddings
):
    _, part_id = remembered_sister(client, internal, embeddings)
    llm.drafts = [{"text": "You mentioned your sister in Haifa [M1].", "cited_ids": ["M1"]}]
    send(client, part_id, MISS_SISTER)

    history = client.get(f"/history/weeks/{week_id_of_part(client, part_id)}").json()["messages"]

    assert history[1]["text"] == "You mentioned your sister in Haifa."
    assert history[1]["citations"][0]["id"] == "M1"


class SavedState:
    """Stands in for the chat graph's saved state, read-only: the history route only reads it."""

    def __init__(self, messages: list) -> None:
        self._messages = messages

    def get_state(self, config: dict) -> SimpleNamespace:
        return SimpleNamespace(values={"messages": self._messages})


def test_a_marker_left_in_an_older_message_is_not_shown_in_the_history(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "I had a long day.")
    # A reply saved before the marker rule: its text still carries [M1]. The saved state is stubbed
    # so the old text is exact; the history route is unchanged.
    older = AIMessage(
        content="You told me about your sister [M1].",
        additional_kwargs={"created_at": NOW.isoformat(), "citations": []},
    )
    monkeypatch.setattr(client.app.state, "graph", SavedState([older]))

    history = client.get(f"/history/weeks/{week_id_of_part(client, part_id)}").json()["messages"]

    assert [message["text"] for message in history] == ["You told me about your sister."]


def citations_of(client: TestClient, part_id: str) -> list[Citation]:
    with Session(client.app.state.engine) as session:
        return list(session.scalars(select(Citation).where(Citation.part_id == part_id)))
