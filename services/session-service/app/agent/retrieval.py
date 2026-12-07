"""What one message may cite, and what the model knows about the user.

Research and the user's own memories are what the model may cite. Research is kept above the
research floor (research_min_relevance, on the raw similarity), ranked by similarity plus a small
evidence bonus, and capped. The research behind the user's answer findings is in the same pool:
knowledge-service adds it to the search when it gets the user id. Memories are kept above their own
floor (min_relevance), most similar first, and capped at 5 ([M1..M5]). The user's answers are
background for the prompt: never a source, never cited. Research and the answers are fetched only
when the message needs the library; memories are always fetched. A light reply gets its memories as
context and never cites them (see app.agent.graph).
A knowledge-service or memory-store failure means nothing of that kind, never an error for the user.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, TypeAdapter

from app.knowledge_client import AnsweredQuestion, KnowledgeClient, ResearchHit
from app.memories import Memory, MemoryService
from app.preferences import DEFAULT_ADDRESS_FORM, AddressForm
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
    # The card in the library file, for the transcript. None for a source stored before this field.
    card_id: int | None = None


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
    bonus: Mapping[str, float],
    margin: float,
) -> list[Source]:
    """The research cards the reply may cite.

    The floor: a card needs a raw similarity of at least min_relevance. Among those, the score is
    similarity + the evidence bonus for its level (an unknown level gets none). A card is kept only
    when its score is within margin of the best score, and at most RESEARCH_SOURCES are used, best
    first. Scores are rounded to 9 decimals so that an exact tie is a tie, not a float accident.

    The personal ranking (pref_bonus, from knowledge-service) orders the cards chosen that way, and
    only that: the floor, the margin and the cap pick the same cards with or without it. So a
    preference never adds a card that the floor, the margin or the cap would leave out, and never
    removes one that they keep.
    """

    def score(hit: ResearchHit) -> float:
        return round(hit.score + bonus.get(hit.evidence_level, 0.0), 9)

    def ordered(hit: ResearchHit) -> float:
        return round(score(hit) + hit.pref_bonus, 9)

    usable = [hit for hit in hits if hit.score >= min_relevance]
    ranked = sorted(usable, key=lambda hit: (score(hit), hit.score), reverse=True)
    if not ranked:
        return []
    cutoff = round(score(ranked[0]) - margin, 9)
    close = [hit for hit in ranked if score(hit) >= cutoff][:RESEARCH_SOURCES]
    chosen = sorted(close, key=lambda hit: (ordered(hit), hit.score), reverse=True)
    return [
        Source(
            id=f"R{number}",
            kind="research",
            title=hit.title,
            url=hit.url,
            evidence_level=hit.evidence_level,
            excerpt=hit.chunk_text,
            research_doc_id=hit.id,
            card_id=hit.card_id,
        )
        for number, hit in enumerate(chosen, start=1)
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
    types: list[str] | None = None,
    helped_cards: Sequence[int] = (),
    not_helped_cards: Sequence[int] = (),
    address_form: AddressForm = DEFAULT_ADDRESS_FORM,
) -> Retrieval:
    """What the model may cite and know for one message. Never raises: a failure gives nothing.

    types limits the research to cards of those types; None means every card. helped_cards and
    not_helped_cards are the user's own preferences: they only order the research (see
    research_sources). address_form is the form the questionnaire answers are read in.
    """
    research = _or_empty(
        "research search",
        lambda: research_sources(
            knowledge.search(
                query,
                RESEARCH_CANDIDATES,
                user_id,
                types=types,
                helped_cards=helped_cards,
                not_helped_cards=not_helped_cards,
            ),
            min_relevance=settings.research_min_relevance,
            bonus=settings.evidence_bonus,
            margin=settings.research_margin,
        ),
    )
    background = _or_empty(
        "questionnaire",
        lambda: background_answers(knowledge.answers(user_id, address_form)),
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
