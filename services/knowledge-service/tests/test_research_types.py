"""The types filter of POST /research/search: understanding and solution cards.

A card matches a filter when it shares at least one allowed type. Without the filter, every card
is a candidate. The library is the real cards file, loaded at startup by the fixtures.
"""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import Answer, AnswerFinding, ResearchDoc
from helpers import question_ids


def library_docs(db: Session) -> list[ResearchDoc]:
    return list(db.scalars(select(ResearchDoc).where(ResearchDoc.card_id.is_not(None))))


def solution_only_ids(db: Session) -> set[int]:
    return {doc.card_id for doc in library_docs(db) if set(doc.types) == {"solution"}}


def test_an_understanding_filter_never_returns_a_solution_only_card(
    client: TestClient, db: Session
):
    assert solution_only_ids(db)  # the library has solution-only cards, so the filter is tested

    results = client.post(
        "/research/search",
        json={
            "query": "loneliness and small everyday contact",
            "k": 20,
            "types": ["understanding"],
        },
    ).json()

    assert len(results) == 20
    assert not {chunk["card_id"] for chunk in results} & solution_only_ids(db)
    assert all("understanding" in chunk["types"] for chunk in results)


def test_a_card_with_both_types_is_returned_for_either_filter(client: TestClient, db: Session):
    both = [doc for doc in library_docs(db) if set(doc.types) == {"understanding", "solution"}]
    assert both
    card = both[0]

    for types in (["understanding"], ["solution"]):
        results = client.post(
            "/research/search", json={"query": card.title, "k": 20, "types": types}
        ).json()
        assert card.card_id in {chunk["card_id"] for chunk in results}, types


def test_a_solution_filter_makes_every_solution_card_a_candidate(client: TestClient, db: Session):
    # Ten cards share a solution type, so with k=20 every one of them comes back, for any query.
    solution_ids = solution_only_ids(db) | {
        doc.card_id for doc in library_docs(db) if "solution" in doc.types
    }

    results = client.post(
        "/research/search",
        json={"query": "a question unrelated to the library", "k": 20, "types": ["solution"]},
    ).json()

    assert solution_ids <= {chunk["card_id"] for chunk in results}
    assert all("solution" in chunk["types"] for chunk in results)


def test_a_finding_of_a_solution_only_card_is_not_returned_for_an_understanding_filter(
    client: TestClient, db: Session
):
    solution = next(doc for doc in library_docs(db) if set(doc.types) == {"solution"})
    answer = Answer(user_id="noa", question_id=question_ids(client)[0], text="Synthetic answer.")
    db.add(answer)
    db.flush()
    db.add(AnswerFinding(answer_id=answer.id, research_doc_id=solution.id, finding="Synthetic."))
    db.commit()
    query = "a question unrelated to the library, in plain words"

    without_filter = client.post(
        "/research/search", json={"query": query, "k": 1, "user_id": "noa"}
    ).json()
    with_filter = client.post(
        "/research/search",
        json={"query": query, "k": 1, "user_id": "noa", "types": ["understanding"]},
    ).json()

    assert solution.card_id in {chunk["card_id"] for chunk in without_filter}
    assert solution.card_id not in {chunk["card_id"] for chunk in with_filter}


def test_an_empty_types_list_is_refused(client: TestClient):
    response = client.post("/research/search", json={"query": "routines", "types": []})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_an_unknown_type_is_refused(client: TestClient):
    response = client.post("/research/search", json={"query": "routines", "types": ["advice"]})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
