"""What the model may cite for one message: research, and the user's own answers.

Research is kept above the relevance threshold, ranked by similarity x evidence weight, and capped.
The user's answers are the questionnaire answers that have mapped findings, in question order, and
capped. Memories ([M1..]) join here in step 8. A knowledge-service failure means no sources of that
kind, never an error for the user.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from typing import Literal

from pydantic import BaseModel

from app.knowledge_client import AnsweredQuestion, KnowledgeClient, ResearchHit
from app.settings import Settings

logger = logging.getLogger(__name__)

RESEARCH_CANDIDATES = 6  # search results asked for; the threshold and the ranking pick from these
RESEARCH_SOURCES = 3  # R1..R3 reach the model
QUESTIONNAIRE_SOURCES = 5  # Q1..Q5 reach the model


class Source(BaseModel):
    """One numbered source the model may cite. `id` is the label in the text, such as R1."""

    id: str
    kind: Literal["research", "questionnaire"]
    title: str
    url: str | None
    evidence_level: str
    excerpt: str
    research_doc_id: int | None = None
    answer_id: int | None = None


def research_sources(
    hits: Sequence[ResearchHit],
    *,
    min_relevance: float,
    weights: Mapping[str, float],
) -> list[Source]:
    usable = [hit for hit in hits if hit.score >= min_relevance]
    ranked = sorted(
        usable,
        key=lambda hit: hit.score * weights.get(hit.evidence_level, 0.0),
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


def questionnaire_sources(answers: Sequence[AnsweredQuestion]) -> list[Source]:
    """One source per answer with findings. Its excerpt quotes the answer and its best finding."""
    usable = [answer for answer in answers if answer.findings]
    sources: list[Source] = []
    for number, answer in enumerate(usable[:QUESTIONNAIRE_SOURCES], start=1):
        best = answer.findings[0]
        sources.append(
            Source(
                id=f"Q{number}",
                kind="questionnaire",
                title=f"Your answer: {answer.question_text}",
                url=best.url,
                evidence_level=best.evidence_level,
                excerpt=f'You wrote: "{answer.text}" Research on this: {best.finding}',
                research_doc_id=best.research_doc_id,
                answer_id=answer.id,
            )
        )
    return sources


def gather(
    knowledge: KnowledgeClient,
    settings: Settings,
    *,
    user_id: str,
    query: str,
) -> list[Source]:
    """The sources for one message. Never raises: a failed call gives no sources of that kind."""
    research = _or_none(
        "research search",
        lambda: research_sources(
            knowledge.search(query, RESEARCH_CANDIDATES),
            min_relevance=settings.min_relevance,
            weights=settings.evidence_weights,
        ),
    )
    questionnaire = _or_none(
        "questionnaire",
        lambda: questionnaire_sources(knowledge.answers(user_id)),
    )
    return [*research, *questionnaire]


def _or_none(what: str, fetch: Callable[[], list[Source]]) -> list[Source]:
    try:
        return fetch()
    except Exception as exc:  # any failure, including a missing token: continue with no sources
        logger.warning(
            "knowledge-service %s failed (%s): continuing with no sources",
            what,
            type(exc).__name__,
        )
        return []
