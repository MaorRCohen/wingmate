"""insight-service's calls to session-service's /internal API. Each call carries the internal
token.

Callers decide what a failure means: a summary that cannot read its transcript is saved later, by
the heartbeat; a memory write that fails keeps the summary.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

import httpx
from pydantic import BaseModel
from wingmate_common import internal_headers


class SessionUnavailable(Exception):
    """session-service could not be reached, or answered with an error."""


class CitedCard(BaseModel):
    card_id: int
    title: str


class TranscriptMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str
    at: datetime | None = None
    reaction: str | None = None  # user messages: none, wants_help or no_help
    cited_card_ids: list[int] = []
    cited_cards: list[CitedCard] = []


class PartTranscript(BaseModel):
    user_id: uuid.UUID
    week_id: uuid.UUID
    status: str
    messages: list[TranscriptMessage]
    agreed_task: str | None = None


class PausedPart(BaseModel):
    user_id: uuid.UUID
    part_id: uuid.UUID
    week_id: uuid.UUID


class ClosedWeek(BaseModel):
    user_id: uuid.UUID
    week_id: uuid.UUID


class ReminderCandidate(BaseModel):
    """A user who turned reminder emails on, with what the reminder rules need. No address."""

    user_id: uuid.UUID
    registered_at: datetime
    last_conversation_at: datetime | None  # the last message of any part; None when never talked
    minutes_left: int  # this week, rounded down
    next_reset_at: datetime


class EmailAnswer(BaseModel):
    email: str


@dataclass(frozen=True)
class FactIn:
    """One memory fact for session-service. `source` is "conversation" or "user" (a tip)."""

    kind: str
    text: str
    source_part_id: uuid.UUID
    source: str = "conversation"


class SessionClient:
    def __init__(
        self,
        base_url: str,
        *,
        timeout_s: float,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._http = httpx.Client(base_url=base_url, timeout=timeout_s, transport=transport)

    def transcript(self, part_id: uuid.UUID) -> PartTranscript:
        response = self._send("GET", f"/internal/parts/{part_id}/transcript")
        return PartTranscript.model_validate(response.json())

    def paused_parts(
        self, since: datetime | None = None, week_id: uuid.UUID | None = None
    ) -> list[PausedPart]:
        """The parts paused or closed since a time, or of one week. At least one is needed."""
        params: dict[str, str] = {}
        if since is not None:
            params["since"] = since.isoformat()
        if week_id is not None:
            params["week_id"] = str(week_id)
        response = self._send("GET", "/internal/parts/paused", params=params)
        return [PausedPart.model_validate(item) for item in response.json()]

    def closed_weeks(self, since: datetime) -> list[ClosedWeek]:
        response = self._send("GET", "/internal/weeks/closed", params={"since": since.isoformat()})
        return [ClosedWeek.model_validate(item) for item in response.json()]

    def reminder_candidates(self) -> list[ReminderCandidate]:
        response = self._send("GET", "/internal/reminder-candidates")
        return [ReminderCandidate.model_validate(item) for item in response.json()]

    def user_email(self, user_id: uuid.UUID, purpose: str = "reminder") -> str | None:
        """The address of a user, read at send time, for one purpose. None when session-service has
        none for it (404: reminders off, an unknown user, a user being deleted, or a purpose it does
        not offer yet)."""
        response = self._request(
            "GET", f"/internal/users/{user_id}/email", params={"purpose": purpose}
        )
        if response.status_code == 404:
            return None
        if not response.is_success:
            raise SessionUnavailable(f"session-service answered {response.status_code}")
        return EmailAnswer.model_validate(response.json()).email

    def write_facts(self, user_id: uuid.UUID, facts: list[FactIn]) -> None:
        body = {
            "facts": [
                {
                    "kind": fact.kind,
                    "text": fact.text,
                    "source_part_id": str(fact.source_part_id),
                    "source": fact.source,
                }
                for fact in facts
            ]
        }
        self._send("POST", f"/internal/users/{user_id}/memories", json=body)

    def _request(self, method: str, path: str, **kwargs: object) -> httpx.Response:
        try:
            return self._http.request(method, path, headers=internal_headers(), **kwargs)
        except httpx.HTTPError as exc:
            raise SessionUnavailable(type(exc).__name__) from exc

    def _send(self, method: str, path: str, **kwargs: object) -> httpx.Response:
        response = self._request(method, path, **kwargs)
        if not response.is_success:
            raise SessionUnavailable(f"session-service answered {response.status_code}")
        return response
