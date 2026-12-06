"""Phrasings and the model marker: a card is scored by its best vector, and vectors from another
model are never compared. The vectors are unit vectors, so every similarity is known in advance.
"""

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import CardPhrasing, ResearchDoc
from app.embeddings import EMBEDDING_DIM
from app.research_library import load_cards, load_research_library
from app.service import KnowledgeService
from vectors import VectorEmbedder, add_card, add_phrasing, unit


def test_a_card_is_found_through_its_phrasing_even_when_its_own_vector_is_far(db: Session):
    # Card 1's own vector is orthogonal to the query; its phrasing is the query exactly.
    add_card(db, 1, unit(0))
    add_phrasing(db, 1, "synthetic phrasing", unit(1))
    add_card(db, 2, unit(2))
    db.commit()
    service = KnowledgeService(db, VectorEmbedder({"query": unit(1)}))

    hits = service.search("query", k=5)

    assert [hit.doc.card_id for hit in hits] == [1, 2]
    assert hits[0].score == pytest.approx(1.0)
    assert hits[1].score == pytest.approx(0.0)


def test_the_best_of_several_phrasings_counts(db: Session):
    add_card(db, 1, unit(0))
    add_phrasing(db, 1, "weak", unit(3))
    add_phrasing(db, 1, "strong", unit(4))
    db.commit()
    query = [0.0] * EMBEDDING_DIM
    query[3] = 0.6
    query[4] = 0.8  # similar to both phrasings, most to the second: best is 0.8
    service = KnowledgeService(db, VectorEmbedder({"query": query}))

    [hit] = service.search("query", k=1)

    assert hit.score == pytest.approx(0.8)


def test_a_phrasing_from_another_model_is_not_compared(db: Session):
    add_card(db, 1, unit(0))
    add_phrasing(db, 1, "old model", unit(1), model="old-model")
    db.commit()
    service = KnowledgeService(db, VectorEmbedder({"query": unit(1)}))

    [hit] = service.search("query", k=1)

    assert hit.score == pytest.approx(0.0)  # only the card's own vector counts


def test_a_card_from_another_model_is_not_searched_at_all(db: Session):
    add_card(db, 1, unit(0), model="old-model")
    add_card(db, 2, unit(0))
    db.commit()
    service = KnowledgeService(db, VectorEmbedder({"query": unit(0)}))

    hits = service.search("query", k=5)

    assert [hit.doc.card_id for hit in hits] == [2]


def test_the_types_filter_applies_to_phrasing_matches_too(db: Session):
    add_card(db, 1, unit(0), types=["solution"])
    add_phrasing(db, 1, "phrasing", unit(1))
    db.commit()
    service = KnowledgeService(db, VectorEmbedder({"query": unit(1)}))

    assert service.search("query", k=5, types=["understanding"]) == []
    assert [hit.doc.card_id for hit in service.search("query", k=5, types=["solution"])] == [1]


def test_loading_the_library_stores_one_phrasing_row_per_phrasing(db: Session, embedder):
    cards = load_cards()

    load_research_library(db, embedder, cards)

    expected = sum(len(card.user_phrasings) for card in cards)
    assert db.scalar(select(func.count()).select_from(CardPhrasing)) == expected
    assert db.scalar(
        select(func.count()).select_from(CardPhrasing).where(CardPhrasing.embed_model.is_(None))
    ) == 0


def test_loading_again_with_the_same_model_embeds_nothing(db: Session, embedder):
    cards = load_cards()
    load_research_library(db, embedder, cards)
    embedded = len(embedder.calls)

    load_research_library(db, embedder, cards)

    assert len(embedder.calls) == embedded


def test_a_new_model_name_embeds_every_card_and_phrasing_again(db: Session, embedder):
    cards = load_cards()
    load_research_library(db, embedder, cards)
    phrasings = sum(len(card.user_phrasings) for card in cards)
    before = len(embedder.calls)

    embedder.model_id = "another-model"
    load_research_library(db, embedder, cards)

    assert len(embedder.calls) - before == len(cards) + phrasings
    stale_docs = select(func.count()).select_from(ResearchDoc)
    stale_phrasings = select(func.count()).select_from(CardPhrasing)
    assert db.scalar(stale_docs.where(ResearchDoc.embed_model != "another-model")) == 0
    assert db.scalar(stale_phrasings.where(CardPhrasing.embed_model != "another-model")) == 0


def test_a_changed_phrasing_is_embedded_and_the_removed_one_is_deleted(db: Session, embedder):
    cards = load_cards()
    load_research_library(db, embedder, cards)
    changed = [card.model_copy(deep=True) for card in cards]
    removed_text = changed[0].user_phrasings[0]
    changed[0].user_phrasings[0] = "Synthetic replacement phrasing."
    before = len(embedder.calls)

    load_research_library(db, embedder, changed)

    assert len(embedder.calls) - before == 1  # only the new text is embedded
    texts = set(db.scalars(select(CardPhrasing.text).where(CardPhrasing.card_id == cards[0].id)))
    assert "Synthetic replacement phrasing." in texts
    assert removed_text not in texts
