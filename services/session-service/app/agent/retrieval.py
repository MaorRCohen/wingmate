"""What one message may cite, and what the model knows about the user.

Research and the user's own memories are what the model may cite. Research is kept above the
relevance threshold, ranked by relevance first (the evidence level breaks ties within a relevance
band), and capped. The research behind the user's answer findings is in the same pool:
knowledge-service adds it to the search when it gets the user id. Memories are kept above
the same threshold, most similar first, and capped at 5
([M1..M5]). The user's answers are background for the prompt: never a source, never cited.
A knowledge-service or memory-store failure means nothing of that kind, never an error for the user.
"""

from __future__ import annotations

import logging
import math
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, TypeAdapter

from app.knowledge_client import AnsweredQuestion, KnowledgeClient, ResearchHit
from app.memories import Memory, MemoryService
from app.settings import Settings

logger = logging.getLogger(__name__)

RESEARCH_CANDIDATES = 6  # search results asked for; the threshold and the ranking pick from these
RESEARCH_SOURCES = 3  # R1..R3 reach the model
MEMORY_CANDIDATES = 5  # the nearest memories asked for; the threshold keeps some of them
MEMORY_SOURCES = 5  # M1..M5 reach the model


class Source(BaseModel):
    """One numbered research source the model may cite. `id` is the label in the text: R1."""

    id: str
    kind: Literal["research"]
    title: str
    url: str | None
    evidence_level: str
    excerpt: str
    research_doc_id: int


class MemorySource(BaseModel):
    """One of the user's memories the model may cite. `id` is the label in the text, such as M1."""

    id: str
    kind: Literal["memory"]
    text: str
    date: str  # YYYY-MM-DD: the day the memory's text was last written, in the week timezone
    memory_key: str


# Either kind of source, told apart by `kind` when a stored dict is read back.
SOURCE_ADAPTER: TypeAdapter[Source | MemorySource] = TypeAdapter(
    Annotated[Source | MemorySource, Field(discriminator="kind")]
)


class Background(BaseModel):
    """One of the user's questionnaire answers. It informs the reply and is never cited."""

    question: str
    answer: str


@dataclass(frozen=True)
class Retrieval:
    sources: list[Source]
    background: list[Background]


def research_sources(
    hits: Sequence[ResearchHit],
    *,
    min_relevance: float,
    weights: Mapping[str, float],
    tie_band: float,
) -> list[Source]:
    """Ranks by relevance first. Similarities are grouped into bands of tie_band (0.05 by default).

    Sort key, highest first: the relevance band, then the evidence weight (high, medium, low), then
    the similarity itself. So a card in a higher band always wins. Within a band the evidence level
    decides, and within one level the more similar card comes first. An unknown level weighs 0.
    """
    usable = [hit for hit in hits if hit.score >= min_relevance]
    ranked = sorted(
        usable,
        key=lambda hit: (
            math.floor(round(hit.score / tie_band, 6)),
            weights.get(hit.evidence_level, 0.0),
            hit.score,
        ),
        reverse=True,
    )
    return [
        Source(
            id=f"R{number}",
            kind="research",
            title=hit.title,
            url=hit.url,
            evidence_level=hit.evidence_level,
            excerpt=hit.chunk_text,
            research_doc_id=hit.id,
        )
        for number, hit in enumerate(ranked[:RESEARCH_SOURCES], start=1)
    ]


def memory_sources(
    found: Sequence[Memory],
    *,
    min_relevance: float,
    zone: ZoneInfo,
) -> list[MemorySource]:
    usable = sorted(
        (memory for memory in found if memory.score >= min_relevance),
        key=lambda memory: memory.score,
        reverse=True,
    )
    return [
        MemorySource(
            id=f"M{number}",
            kind="memory",
            text=memory.text,
            date=memory.updated_at.astimezone(zone).date().isoformat(),
            memory_key=memory.key,
        )
        for number, memory in enumerate(usable[:MEMORY_SOURCES], start=1)
    ]


def background_answers(answers: Sequence[AnsweredQuestion]) -> list[Background]:
    return [Background(question=answer.question_text, answer=answer.text) for answer in answers]


def gather(
    knowledge: KnowledgeClient,
    settings: Settings,
    *,
    user_id: str,
    query: str,
) -> Retrieval:
    """What the model may cite and know for one message. Never raises: a failure gives nothing."""
    research = _or_empty(
        "research search",
        lambda: research_sources(
            knowledge.search(query, RESEARCH_CANDIDATES, user_id),
            min_relevance=settings.min_relevance,
            weights=settings.evidence_weights,
            tie_band=settings.evidence_tie_band,
        ),
    )
    background = _or_empty(
        "questionnaire",
        lambda: background_answers(knowledge.answers(user_id)),
    )
    return Retrieval(sources=research, background=background)


def recall(
    memories: MemoryService,
    settings: Settings,
    *,
    user_id: str,
    query: str,
) -> list[MemorySource]:
    """The user's memories that may be cited for one message. Never raises: a failure gives none."""
    found = _or_empty(
        "memory search",
        lambda: memories.search(uuid.UUID(user_id), query, MEMORY_CANDIDATES),
    )
    return memory_sources(
        found,
        min_relevance=settings.min_relevance,
        zone=ZoneInfo(settings.week_timezone),
    )


def _or_empty[T](what: str, fetch: Callable[[], list[T]]) -> list[T]:
    try:
        return fetch()
    except Exception as exc:  # any failure, including a missing token: continue with nothing
        logger.warning(
            "knowledge-service %s failed (%s): continuing without it",
            what,
            type(exc).__name__,
        )
        return []
