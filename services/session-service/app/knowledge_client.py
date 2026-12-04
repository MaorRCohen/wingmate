"""Calls knowledge-service: research search, and the user's answers with their mapped findings.

Every call carries the internal token. Callers decide what a failure means: retrieval continues
with zero sources when knowledge-service is down.
"""

from __future__ import annotations

import httpx
from pydantic import BaseModel

from wingmate_common import internal_headers

SEARCH_PATH = "/research/search"
QUESTIONNAIRE_PATH = "/users/{user_id}/questionnaire"
REQUEST_TIMEOUT_SECONDS = 5.0


class ResearchHit(BaseModel):
    id: int
    title: str
    url: str | None
    evidence_level: str
    chunk_text: str
    score: float  # cosine similarity to the query, 1.0 = identical direction


class FindingHit(BaseModel):
    research_doc_id: int
    title: str
    url: str | None
    evidence_level: str
    finding: str


class AnsweredQuestion(BaseModel):
    id: int
    question_id: int
    question_text: str
    text: str
    findings: list[FindingHit]  # best match first


class KnowledgeClient:
    def __init__(self, base_url: str, transport: httpx.BaseTransport | None = None) -> None:
        self._http = httpx.Client(
            base_url=base_url, timeout=REQUEST_TIMEOUT_SECONDS, transport=transport
        )

    def search(self, query: str, k: int) -> list[ResearchHit]:
        response = self._http.post(
            SEARCH_PATH, json={"query": query, "k": k}, headers=internal_headers()
        )
        response.raise_for_status()
        return [ResearchHit.model_validate(item) for item in response.json()]

    def answers(self, user_id: str) -> list[AnsweredQuestion]:
        response = self._http.get(
            QUESTIONNAIRE_PATH.format(user_id=user_id), headers=internal_headers()
        )
        response.raise_for_status()
        return [AnsweredQuestion.model_validate(item) for item in response.json()["answers"]]
