"""The research library: the cards file validates, and loading it is idempotent.

The real cards file is validated, and every other card in these tests is synthetic. Embeddings
come from the fake client, so Bedrock is never called.
"""

import copy
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db import Answer, AnswerFinding, ResearchDoc, create_schema
from app.research_library import (
    CARDS_PATH,
    ResearchCard,
    ResearchFile,
    load_research_library,
)
from helpers import INTERNAL_HEADERS


def real_library() -> ResearchFile:
    return ResearchFile.model_validate(json.loads(CARDS_PATH.read_text(encoding="utf-8")))


def synthetic_research_card(**overrides) -> dict:
    card = {
        "id": 900,
        "title": "Synthetic research card",
        "kind": "research",
        "sources": [{"label": "Synthetic 2020", "url": "https://doi.org/10.0000/synthetic"}],
        "read": "full",
        "license": None,
        "finding": "Synthetic finding about routines.",
        "agent_can_offer": "Synthetic offer about a small step.",
        "tags": ["synthetic"],
        "evidence": "Synthetic evidence note",
        "types": ["understanding"],
        "mention_to_user": None,
    }
    card.update(overrides)
    return card


def test_the_cards_file_is_version_1_in_hebrew_with_29_cards():
    library = real_library()

    assert library.version == 1
    assert library.language == "he"
    assert len(library.cards) == 29


def test_every_research_card_has_a_doi_source():
    research = [card for card in real_library().cards if card.kind == "research"]

    assert len(research) == 28
    for card in research:
        assert any(source.url.startswith("https://doi.org/") for source in card.sources), card.id


def test_the_team_knowledge_card_has_no_sources():
    team = [card for card in real_library().cards if card.kind == "team_knowledge"]

    assert len(team) == 1
    assert team[0].sources == []


def test_every_card_has_only_known_types_and_at_least_one():
    for card in real_library().cards:
        assert card.types
        assert set(card.types) <= {"understanding", "solution"}


def test_a_research_card_without_a_doi_source_is_refused():
    data = synthetic_research_card(sources=[{"label": "Synthetic", "url": "https://example.org/a"}])

    with pytest.raises(ValidationError):
        ResearchCard.model_validate(data)


def test_a_team_card_with_a_source_is_refused():
    data = synthetic_research_card(kind="team_knowledge")

    with pytest.raises(ValidationError):
        ResearchCard.model_validate(data)


def test_an_unknown_type_is_refused():
    with pytest.raises(ValidationError):
        ResearchCard.model_validate(synthetic_research_card(types=["advice"]))


def test_duplicate_card_ids_in_the_file_are_refused():
    cards = [synthetic_research_card(), synthetic_research_card()]

    with pytest.raises(ValidationError):
        ResearchFile.model_validate({"version": 1, "language": "he", "cards": cards})


def test_loading_the_library_twice_creates_each_card_once_and_embeds_once(
    engine: Engine, db: Session, embedder
):
    create_schema(engine)
    cards = real_library().cards

    load_research_library(db, embedder, cards)
    embedded_once = len(embedder.calls)
    load_research_library(db, embedder, cards)

    assert db.scalar(select(func.count()).select_from(ResearchDoc)) == 29
    assert db.scalar(select(func.count(func.distinct(ResearchDoc.card_id)))) == 29
    assert len(embedder.calls) == embedded_once  # nothing changed, so nothing is embedded again


def test_a_changed_card_is_updated_and_embedded_again(
    engine: Engine, db: Session, embedder
):
    create_schema(engine)
    cards = real_library().cards
    load_research_library(db, embedder, cards)
    before = len(embedder.calls)
    changed = copy.deepcopy(cards)
    changed[0].finding = "Synthetic changed finding."

    load_research_library(db, embedder, changed)

    doc = db.scalar(select(ResearchDoc).where(ResearchDoc.card_id == cards[0].id))
    assert doc.finding == "Synthetic changed finding."
    assert doc.chunk_text == "Synthetic changed finding."
    assert len(embedder.calls) == before + 1


def test_a_card_removed_from_the_file_leaves_the_library(engine: Engine, db: Session, embedder):
    create_schema(engine)
    cards = real_library().cards
    load_research_library(db, embedder, cards)

    load_research_library(db, embedder, cards[1:])

    assert db.scalar(select(func.count()).select_from(ResearchDoc)) == 28
    assert db.scalar(
        select(func.count()).select_from(ResearchDoc).where(ResearchDoc.card_id == cards[0].id)
    ) == 0


def test_the_three_old_placeholder_docs_and_their_findings_go_but_answers_stay(
    app: FastAPI, db: Session, embedder
):
    with TestClient(app, headers=INTERNAL_HEADERS):
        pass  # the first start creates the schema, the questions and the library
    placeholder = ResearchDoc(
        title="Synthetic placeholder (old)",
        publisher="synthetic test source",
        url=None,
        evidence_level="placeholder",
        topic="synthetic",
        chunk_text="Synthetic old placeholder text.",
        embedding=embedder.embed("Synthetic old placeholder text."),
    )  # card_id stays NULL: the old placeholders were never cards
    db.add(placeholder)
    db.flush()
    answer = Answer(user_id="noa", question_id=1, text="Synthetic answer.")
    db.add(answer)
    db.flush()
    db.add(
        AnswerFinding(
            answer_id=answer.id,
            research_doc_id=placeholder.id,
            finding="Synthetic old placeholder text.",
        )
    )
    db.commit()

    with TestClient(app, headers=INTERNAL_HEADERS):
        pass  # the next start loads the library and removes the placeholder

    db.expire_all()
    assert db.scalar(select(func.count()).select_from(ResearchDoc)) == 29
    assert db.scalar(
        select(func.count()).select_from(ResearchDoc).where(ResearchDoc.card_id.is_(None))
    ) == 0
    assert db.scalar(select(func.count()).select_from(AnswerFinding)) == 0
    assert db.scalar(select(func.count()).select_from(Answer)) == 1
