"""Request and response bodies. Errors are not defined here: they use wingmate_common errors."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order: int
    text: str
    depth: Literal["short", "deeper"]
    is_required: bool


class AnswerIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    user_id: str = Field(min_length=1, max_length=64)
    question_id: int = Field(ge=1)
    text: str = Field(min_length=1, max_length=2000)


class FindingOut(BaseModel):
    research_doc_id: int
    title: str
    publisher: str
    url: str | None
    evidence_level: str
    finding: str


class AnswerOut(BaseModel):
    id: int
    user_id: str
    question_id: int
    text: str
    answered_at: datetime
    findings: list[FindingOut]


class AnsweredOut(BaseModel):
    """One of the user's answers, with its question's text and the findings mapped to it."""

    id: int
    question_id: int
    question_text: str
    text: str
    answered_at: datetime  # when the answer was last saved (an edit moves it)
    findings: list[FindingOut]


class QuestionnaireOut(BaseModel):
    answered_count: int
    next_question: QuestionOut | None
    can_skip: bool
    answers: list[AnsweredOut]  # in question order, best finding first within each answer


class SearchIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    query: str = Field(min_length=1, max_length=1000)
    k: int = Field(default=3, ge=1, le=20)
    # When set, the research docs behind this user's answer findings are candidates too, scored
    # the same way. They come back beyond the k best library matches.
    user_id: str | None = Field(default=None, min_length=1, max_length=64)
    # A card matches when it shares at least one of these types. Omitted = every card.
    types: list[Literal["understanding", "solution"]] | None = Field(default=None, min_length=1)
    # The user's own preferences (card ids). They only change the order of the cards returned, by
    # PREFERENCE_BONUS; see KnowledgeService.search. Omitted or empty = no personal ranking.
    helped_cards: list[int] | None = Field(default=None, max_length=200)
    not_helped_cards: list[int] | None = Field(default=None, max_length=200)


class SourceOut(BaseModel):
    label: str
    url: str


class ResearchChunkOut(BaseModel):
    id: int  # the research_doc row
    card_id: int | None
    title: str
    kind: str | None
    publisher: str
    url: str | None
    sources: list[SourceOut] | None
    read: str | None
    license: str | None
    finding: str | None
    agent_can_offer: str | None
    tags: list[str] | None
    evidence: str | None  # the Hebrew explanation of the evidence, as written
    evidence_level: str  # high, medium or low: the structured level session-service ranks by
    study_design: str | None
    sample_size: int | None
    n_studies: int | None
    types: list[str] | None
    mention_to_user: str | None
    # The personal ranking's adjustment: +0.04, -0.04 or 0. Not part of the score.
    pref_bonus: float = 0.0
    topic: str  # the card's first tag (kept for the older response shape)
    chunk_text: str  # the card's finding, the text that is cited
    score: float
