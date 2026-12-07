"""The personal ranking: helped and not-helped cards move a search's order by a small bonus,
and never add or remove a card. Synthetic data only.

Two synthetic cards with the same text have the same similarity exactly, so a preference alone
decides which comes first. The words are invented, so the library's own cards do not match them.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import ResearchDoc
from app.service import PREFERENCE_BONUS, preference_bonus

QUERY = "zephyr marmalade quasar"


def card_of(db: Session, doc_id: int) -> int:
    return db.get(ResearchDoc, doc_id).card_id


def search(client: TestClient, **body) -> list[dict]:
    return client.post("/research/search", json={"query": QUERY, **body}).json()


def twins(add_research_doc) -> tuple[int, int]:
    """Two synthetic cards with the same text, so the same score."""
    first = add_research_doc(title="Synthetic twin one", chunk_text=QUERY)
    second = add_research_doc(title="Synthetic twin two", chunk_text=QUERY)
    return first, second


def test_the_bonus_is_plus_or_minus_the_preference_step_and_zero_otherwise():
    assert PREFERENCE_BONUS == 0.04
    assert preference_bonus(7, helped=[7], not_helped=[]) == PREFERENCE_BONUS
    assert preference_bonus(7, helped=[], not_helped=[7]) == -PREFERENCE_BONUS
    assert preference_bonus(7, helped=[], not_helped=[]) == 0.0
    assert preference_bonus(None, helped=[7], not_helped=[]) == 0.0


def test_a_card_in_both_lists_counts_as_not_helped():
    assert preference_bonus(7, helped=[7], not_helped=[7]) == -PREFERENCE_BONUS


def test_without_preferences_every_bonus_is_zero(client: TestClient, add_research_doc):
    twins(add_research_doc)

    chunks = search(client, k=2)

    assert [chunk["pref_bonus"] for chunk in chunks] == [0.0, 0.0]


def test_a_helped_card_with_an_equal_score_comes_first(
    client: TestClient, add_research_doc, db: Session
):
    first, second = twins(add_research_doc)

    chunks = search(client, k=2, helped_cards=[card_of(db, second)])

    assert [chunk["id"] for chunk in chunks] == [second, first]
    assert chunks[0]["pref_bonus"] == PREFERENCE_BONUS
    assert chunks[1]["pref_bonus"] == 0.0


def test_a_not_helped_card_with_an_equal_score_goes_last(
    client: TestClient, add_research_doc, db: Session
):
    first, second = twins(add_research_doc)

    chunks = search(client, k=2, not_helped_cards=[card_of(db, first)])

    assert [chunk["id"] for chunk in chunks] == [second, first]
    assert chunks[1]["pref_bonus"] == -PREFERENCE_BONUS


def test_the_score_is_never_changed_by_a_preference(
    client: TestClient, add_research_doc, db: Session
):
    first, second = twins(add_research_doc)
    before = {chunk["id"]: chunk["score"] for chunk in search(client, k=2)}

    after = search(
        client, k=2, helped_cards=[card_of(db, second)], not_helped_cards=[card_of(db, first)]
    )

    assert {chunk["id"]: chunk["score"] for chunk in after} == before


def test_a_preference_never_adds_a_card_beyond_k(client: TestClient, add_research_doc, db: Session):
    first, second = twins(add_research_doc)
    (top,) = [chunk["id"] for chunk in search(client, k=1)]
    other = second if top == first else first

    chunks = search(client, k=1, helped_cards=[card_of(db, other)])

    assert [chunk["id"] for chunk in chunks] == [top]  # the set is fixed by similarity alone


def test_a_not_helped_card_is_never_removed(client: TestClient, add_research_doc, db: Session):
    first, second = twins(add_research_doc)

    chunks = search(client, k=2, not_helped_cards=[card_of(db, first)])

    assert sorted(chunk["id"] for chunk in chunks) == sorted([first, second])


def test_preferences_must_be_card_ids_or_the_request_is_refused(client: TestClient):
    response = client.post("/research/search", json={"query": QUERY, "helped_cards": ["seven"]})

    assert response.status_code == 422


@pytest.mark.parametrize("field", ["helped_cards", "not_helped_cards"])
def test_an_empty_list_of_preferences_is_the_same_as_none(
    client: TestClient, add_research_doc, field: str
):
    twins(add_research_doc)

    plain = search(client, k=2)
    empty = search(client, k=2, **{field: []})

    assert [chunk["id"] for chunk in empty] == [chunk["id"] for chunk in plain]
