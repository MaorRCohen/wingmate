"""The research library: the cards in data/research_cards.json, validated and loaded.

The cards file is the source of truth. Loading is an upsert by card_id: a new card is embedded and
added, a changed card is updated and embedded again, and an unchanged card is left alone (no
embedding call). A card that is no longer in the file is removed. So are the old placeholder rows,
which have no card_id. The embedding text is the title, the finding and what the agent can offer.
Each card's user_phrasings are embedded on their own (card_phrasing rows), and every vector records
the model that made it: a vector from another model is embedded again.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.db import CardPhrasing, ResearchDoc
from app.embeddings import EmbeddingClient

CARDS_PATH = Path(__file__).resolve().parent.parent / "data" / "research_cards.json"
DOI_PREFIX = "https://doi.org/"
TEAM_PUBLISHER = "Wingmate team"

CardKind = Literal["research", "team_knowledge"]
CardType = Literal["understanding", "solution"]
# The structured evidence level, approved per card. It is what session-service ranks by.
EvidenceLevel = Literal["high", "medium", "low"]
StudyDesign = Literal[
    "meta_analysis",
    "systematic_review",
    "umbrella_review",
    "scoping_review",
    "narrative_review",
    "rct",
    "longitudinal",
    "experience_sampling",
    "cross_sectional",
    "observational",
    "mixed",
    "team_knowledge",
]
TEAM_EVIDENCE_LEVEL = "low"  # a team card is team knowledge, not research: never rated higher


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1)
    url: str = Field(pattern=r"^https://")


class ResearchCard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(ge=1)
    title: str = Field(min_length=1)
    kind: CardKind
    sources: list[Source]
    read: Literal["full", "abstract"] | None
    license: str | None
    finding: str = Field(min_length=1)
    agent_can_offer: str = Field(min_length=1)
    tags: list[str] = Field(min_length=1)
    # Short sentences in the words a user might write, matched like the card itself (see search).
    user_phrasings: list[str] = Field(min_length=3, max_length=4)
    evidence: str = Field(min_length=1)  # the Hebrew explanation of the evidence, as written
    evidence_level: EvidenceLevel
    study_design: StudyDesign
    sample_size: int | None = Field(ge=1)
    n_studies: int | None = Field(ge=1)
    types: list[CardType] = Field(min_length=1)
    mention_to_user: str | None

    @model_validator(mode="after")
    def sources_and_level_match_the_kind(self) -> ResearchCard:
        if self.kind == "research" and not any(s.url.startswith(DOI_PREFIX) for s in self.sources):
            raise ValueError(f"research card {self.id} needs at least one {DOI_PREFIX} source")
        if self.kind == "team_knowledge" and self.sources:
            raise ValueError(f"team_knowledge card {self.id} has no sources")
        if self.kind == "team_knowledge" and self.evidence_level != TEAM_EVIDENCE_LEVEL:
            raise ValueError(
                f"team_knowledge card {self.id} must have evidence_level {TEAM_EVIDENCE_LEVEL}"
            )
        if len(set(self.types)) != len(self.types):
            raise ValueError(f"card {self.id} lists a type twice")
        if any(not phrasing.strip() for phrasing in self.user_phrasings):
            raise ValueError(f"card {self.id} has an empty user phrasing")
        if len(set(self.user_phrasings)) != len(self.user_phrasings):
            raise ValueError(f"card {self.id} lists a user phrasing twice")
        return self


class ResearchFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Literal[3]
    language: Literal["he"]
    cards: list[ResearchCard] = Field(min_length=1)

    @model_validator(mode="after")
    def ids_are_unique(self) -> ResearchFile:
        ids = [card.id for card in self.cards]
        if len(set(ids)) != len(ids):
            raise ValueError("card ids must be unique")
        return self


def load_cards(path: Path = CARDS_PATH) -> list[ResearchCard]:
    """The validated cards. Raises if the file is not valid: the service then does not start."""
    return ResearchFile.model_validate(json.loads(path.read_text(encoding="utf-8"))).cards


def doc_values(card: ResearchCard) -> dict[str, Any]:
    """The row for one card. The older columns (publisher, url, topic, chunk_text) are filled from
    the card, so the response the other services read keeps its shape. evidence_level is the
    structured level (high, medium, low); the Hebrew text stays in evidence."""
    labels = [source.label for source in card.sources]
    return {
        "card_id": card.id,
        "title": card.title,
        "publisher": "; ".join(labels) if labels else TEAM_PUBLISHER,
        "url": card.sources[0].url if card.sources else None,
        "evidence_level": card.evidence_level,
        "topic": card.tags[0],
        "chunk_text": card.finding,
        "kind": card.kind,
        "sources": [source.model_dump() for source in card.sources],
        "read": card.read,
        "license": card.license,
        "finding": card.finding,
        "agent_can_offer": card.agent_can_offer,
        "tags": card.tags,
        "evidence": card.evidence,
        "study_design": card.study_design,
        "sample_size": card.sample_size,
        "n_studies": card.n_studies,
        "types": card.types,
        "mention_to_user": card.mention_to_user,
    }


def embedding_text(card: ResearchCard) -> str:
    return f"{card.title}\n{card.finding}\n{card.agent_can_offer}"


def load_research_library(
    session: Session, embedder: EmbeddingClient, cards: Sequence[ResearchCard]
) -> None:
    """Makes the research_doc and card_phrasing rows match the cards, and commits once at the end.

    A card is embedded again when it is new, its content changed, or its vector came from another
    model. A phrasing is embedded again when it is new or its vector came from another model.
    Raises when an embedding fails. Nothing is then committed: the caller rolls back.
    """
    model = embedder.model_id
    wanted = [card.id for card in cards]
    # Cards that left the file, and the old placeholders (no card_id). Answer findings and phrasings
    # that point at a removed row go with it: both cascade.
    session.execute(
        delete(ResearchDoc).where(
            or_(ResearchDoc.card_id.is_(None), ResearchDoc.card_id.not_in(wanted))
        )
    )

    # Decide what to embed first, so each kind is embedded in one call.
    docs = {doc.card_id: doc for doc in session.scalars(select(ResearchDoc))}
    changed: list[tuple[ResearchCard, ResearchDoc | None, dict[str, Any]]] = []
    for card in cards:
        values = doc_values(card)
        doc = docs.get(card.id)
        if (
            doc is None
            or doc.embed_model != model
            or any(getattr(doc, key) != value for key, value in values.items())
        ):
            changed.append((card, doc, values))
    doc_vectors = (
        embedder.embed_documents([embedding_text(card) for card, _, _ in changed])
        if changed
        else []
    )

    phrasings = {(row.card_id, row.text): row for row in session.scalars(select(CardPhrasing))}
    wanted_pairs = {(card.id, text) for card in cards for text in card.user_phrasings}
    stale_ids = [row.id for key, row in phrasings.items() if key not in wanted_pairs]
    if stale_ids:
        session.execute(delete(CardPhrasing).where(CardPhrasing.id.in_(stale_ids)))
    to_embed: list[tuple[int, str]] = []
    for card in cards:
        for text in card.user_phrasings:
            row = phrasings.get((card.id, text))
            if row is None or row.embed_model != model:
                to_embed.append((card.id, text))
    phrasing_vectors = (
        embedder.embed_documents([text for _, text in to_embed]) if to_embed else []
    )

    for (_card, doc, values), vector in zip(changed, doc_vectors, strict=True):
        if doc is None:
            session.add(ResearchDoc(**values, embed_model=model, embedding=vector))
        else:
            for key, value in values.items():
                setattr(doc, key, value)
            doc.embedding = vector
            doc.embed_model = model
    # Flushed first: a phrasing refers to its card by a foreign key, and without a relationship the
    # unit of work does not order the two inserts.
    session.flush()
    for (card_id, text), vector in zip(to_embed, phrasing_vectors, strict=True):
        row = phrasings.get((card_id, text))
        if row is None:
            session.add(
                CardPhrasing(card_id=card_id, text=text, embed_model=model, embedding=vector)
            )
        else:
            # Updated in place: a delete and an insert with the same (card_id, text) would clash.
            row.embedding = vector
            row.embed_model = model
    session.commit()
