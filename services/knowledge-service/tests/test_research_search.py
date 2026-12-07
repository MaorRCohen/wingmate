import pytest
from fastapi.testclient import TestClient

from helpers import assert_error_format, post_answer, question_ids

CHUNK_FIELDS = {
    "id",
    "card_id",
    "title",
    "kind",
    "publisher",
    "url",
    "sources",
    "read",
    "license",
    "finding",
    "agent_can_offer",
    "tags",
    "evidence",
    "evidence_level",
    "study_design",
    "sample_size",
    "n_studies",
    "types",
    "mention_to_user",
    "topic",
    "chunk_text",
    "score",
    "pref_bonus",
}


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


def test_with_a_user_id_the_research_behind_that_users_findings_is_a_candidate(
    client: TestClient, add_research_doc
):
    add_research_doc(title="Synthetic closer study", chunk_text="volcano lava geology eruption")
    add_research_doc(title="Synthetic mapped study", chunk_text="moving city friends routine")
    post_answer(client, "noa", question_ids(client)[0], "moving city friends routine")
    mapped_ids = {
        finding["research_doc_id"]
        for answer in get_answers(client, "noa")
        for finding in answer["findings"]
    }

    without_user = client.post("/research/search", json={"query": "volcano lava", "k": 1}).json()
    with_user = client.post(
        "/research/search", json={"query": "volcano lava", "k": 1, "user_id": "noa"}
    ).json()

    assert len(without_user) == 1
    assert mapped_ids
    assert mapped_ids <= {chunk["id"] for chunk in with_user}
    assert with_user[0]["id"] == without_user[0]["id"]  # the best library match still comes first


def test_the_findings_of_another_user_are_not_candidates(client: TestClient, add_research_doc):
    add_research_doc(title="Synthetic closer study", chunk_text="volcano lava geology eruption")
    add_research_doc(title="Synthetic mapped study", chunk_text="moving city friends routine")
    post_answer(client, "noa", question_ids(client)[0], "moving city friends routine")

    other = client.post(
        "/research/search", json={"query": "volcano lava", "k": 1, "user_id": "someone-else"}
    ).json()

    assert len(other) == 1


def get_answers(client: TestClient, user_id: str) -> list[dict]:
    return client.get(f"/users/{user_id}/questionnaire").json()["answers"]
