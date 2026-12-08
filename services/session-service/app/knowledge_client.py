"""Calls knowledge-service: research search, the user's answers, and the questionnaire proxy.

Every call carries the internal token. A call that cannot reach knowledge-service, or that gets a
5xx back, raises KnowledgeUnavailable. Callers decide what that means: retrieval continues with
nothing of that kind, and the questionnaire proxy answers 503.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import httpx
from pydantic import BaseModel

from wingmate_common import internal_headers

from app.preferences import DEFAULT_ADDRESS_FORM, AddressForm

SEARCH_PATH = "/research/search"
QUESTIONNAIRE_PATH = "/users/{user_id}/questionnaire"
QUESTIONS_PATH = "/questions"
ANSWERS_PATH = "/answers"
USER_PATH = "/users/{user_id}"
REQUEST_TIMEOUT_SECONDS = 5.0


class KnowledgeUnavailable(Exception):
    """knowledge-service could not be reached, or failed on its side."""


class ResearchHit(BaseModel):
    id: int  # the research_doc row
    card_id: int | None = None  # the card in the library file: the id the insight summaries use
    title: str
    url: str | None
    evidence_level: str
    chunk_text: str
    score: float  # cosine similarity to the query, 1.0 = identical direction
    # The personal ranking's adjustment, from knowledge-service: +0.04, -0.04 or 0. Kept apart from
    # the score, so the relevance floor still judges the similarity alone (see retrieval).
    pref_bonus: float = 0.0


class AnsweredQuestion(BaseModel):
    """One of the user's answers, in their own words. The findings are not needed here."""

    question_text: str
    text: str


class KnowledgeClient:
    def __init__(self, base_url: str, transport: httpx.BaseTransport | None = None) -> None:
        self._http = httpx.Client(
            base_url=base_url, timeout=REQUEST_TIMEOUT_SECONDS, transport=transport
        )

    def search(
        self,
        query: str,
        k: int,
        user_id: str,
        types: list[str] | None = None,
        helped_cards: Sequence[int] = (),
        not_helped_cards: Sequence[int] = (),
    ) -> list[ResearchHit]:
        """The best research for the query, plus the research behind the user's answer findings.

        types limits the cards to those sharing one of the types. Sent only when there are some: an
        empty list is no filter, so it is left out, as None is. The user's helped and not-helped
        cards are sent the same way: knowledge-service orders by them, it never adds or removes.
        """
        body: dict[str, Any] = {"query": query, "k": k, "user_id": user_id}
        if types:
            body["types"] = types
        if helped_cards:
            body["helped_cards"] = list(helped_cards)
        if not_helped_cards:
            body["not_helped_cards"] = list(not_helped_cards)
        response = self._send("POST", SEARCH_PATH, json=body)
        response.raise_for_status()
        return [ResearchHit.model_validate(item) for item in response.json()]

    def answers(
        self, user_id: str, form: AddressForm = DEFAULT_ADDRESS_FORM
    ) -> list[AnsweredQuestion]:
        """The user's answered questions, with the question text in the address form asked."""
        response = self.questionnaire(user_id, form)
        response.raise_for_status()
        return [AnsweredQuestion.model_validate(item) for item in response.json()["answers"]]

    def questionnaire(
        self, user_id: str, form: AddressForm = DEFAULT_ADDRESS_FORM
    ) -> httpx.Response:
        """knowledge-service's questionnaire for the user, in the address form, unchanged. For the
        proxy."""
        return self._send(
            "GET", QUESTIONNAIRE_PATH.format(user_id=user_id), params={"form": form}
        )

    def questions(self, form: AddressForm = DEFAULT_ADDRESS_FORM) -> httpx.Response:
        """The questions in order, in the address form, unchanged (each has is_required). For the
        proxy: the list the tutorial shows. The questionnaire gives only the next question."""
        return self._send("GET", QUESTIONS_PATH, params={"form": form})

    def save_answer(self, user_id: str, question_id: int, text: str) -> httpx.Response:
        """Saves one answer, unchanged. For the proxy: the caller sets the user id."""
        return self._send(
            "POST",
            ANSWERS_PATH,
            json={"user_id": user_id, "question_id": question_id, "text": text},
        )

    def delete_user(self, user_id: str, *, timeout_s: float) -> None:
        """Removes the user's answers and findings. An unknown user is a 204 too."""
        response = self._send("DELETE", USER_PATH.format(user_id=user_id), timeout=timeout_s)
        if not response.is_success:
            raise KnowledgeUnavailable(f"knowledge-service answered {response.status_code}")

    def _send(
        self,
        method: str,
        path: str,
        json: dict[str, Any] | None = None,
        *,
        params: dict[str, str] | None = None,
        timeout: float = REQUEST_TIMEOUT_SECONDS,
    ) -> httpx.Response:
        try:
            response = self._http.request(
                method, path, json=json, params=params, headers=internal_headers(), timeout=timeout
            )
        except httpx.TransportError as exc:
            raise KnowledgeUnavailable(type(exc).__name__) from exc
        if response.status_code >= 500:
            raise KnowledgeUnavailable(f"knowledge-service answered {response.status_code}")
        return response
