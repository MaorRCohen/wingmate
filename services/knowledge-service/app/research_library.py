"""The research library: the cards in data/research_cards.json, validated and loaded.

The cards file is the source of truth. Loading is an upsert by card_id: a new card is embedded and
added, a changed card is updated and embedded again, and an unchanged card is left alone (no
embedding call). A card that is no longer in the file is removed. So are the old placeholder rows,
which have no card_id. The embedding text is the title, the finding and what the agent can offer.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.db import ResearchDoc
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
        return self


class ResearchFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Literal[2]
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
    """Makes the research_doc rows match the cards, and commits once at the end.

    Raises when an embedding fails. Nothing is then written: the caller rolls back.
    """
    wanted = [card.id for card in cards]
    # Cards that left the file, and the old placeholders (no card_id). Answer findings that point at
    # a removed row go with it: answer_finding cascades.
    session.execute(
        delete(ResearchDoc).where(
            or_(ResearchDoc.card_id.is_(None), ResearchDoc.card_id.not_in(wanted))
        )
    )
    rows = {doc.card_id: doc for doc in session.scalars(select(ResearchDoc))}
    for card in cards:
        values = doc_values(card)
        doc = rows.get(card.id)
        if doc is None:
            session.add(ResearchDoc(**values, embedding=embedder.embed(embedding_text(card))))
        elif any(getattr(doc, key) != value for key, value in values.items()):
            for key, value in values.items():
                setattr(doc, key, value)
            doc.embedding = embedder.embed(embedding_text(card))
    session.commit()
