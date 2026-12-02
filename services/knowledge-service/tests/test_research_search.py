import pytest
from fastapi.testclient import TestClient

from helpers import assert_error_format

CHUNK_FIELDS = {"id", "title", "publisher", "url", "evidence_level", "topic", "chunk_text", "score"}


def test_search_returns_top_k_chunks_with_metadata(client: TestClient):
    response = client.post("/research/search", json={"query": "daily routines", "k": 2})

    assert response.status_code == 200
    chunks = response.json()
    assert len(chunks) == 2
    for chunk in chunks:
        assert set(chunk) == CHUNK_FIELDS
        assert chunk["title"]
        assert chunk["publisher"]
        assert chunk["evidence_level"]
    scores = [chunk["score"] for chunk in chunks]
    assert scores == sorted(scores, reverse=True)


def test_most_similar_chunk_comes_first(client: TestClient, add_research_doc):
    volcano_id = add_research_doc(
        title="Synthetic volcano chunk", chunk_text="volcano lava geology eruption"
    )

    chunks = client.post("/research/search", json={"query": "volcano lava", "k": 1}).json()

    assert [chunk["id"] for chunk in chunks] == [volcano_id]


def test_k_defaults_to_3(client: TestClient, add_research_doc):
    add_research_doc(title="Synthetic extra chunk", chunk_text="extra synthetic words")

    response = client.post("/research/search", json={"query": "routines"})

    assert response.status_code == 200
    assert len(response.json()) == 3


@pytest.mark.parametrize(
    "payload",
    [
        {"query": "routines", "k": 0},
        {"query": "routines", "k": 21},
        {"query": "   ", "k": 3},
        {"k": 3},
    ],
    ids=["k-zero", "k-too-large", "blank-query", "missing-query"],
)
def test_invalid_search_returns_structured_422(client: TestClient, payload: dict):
    response = client.post("/research/search", json=payload)

    assert response.status_code == 422
    body = response.json()
    assert_error_format(body)
    assert body["error"]["code"] == "validation_error"
