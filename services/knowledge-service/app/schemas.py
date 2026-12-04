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


class ResearchChunkOut(BaseModel):
    id: int
    title: str
    publisher: str
    url: str | None
    evidence_level: str
    topic: str
    chunk_text: str
    score: float
