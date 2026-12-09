"""Sends session events to insight-service's /internal API. Every call carries the internal token.

Callers decide what a failure means: the budget treats a failed notice as non-fatal.
"""

from __future__ import annotations

import uuid
from typing import Any, Literal

import httpx
from pydantic import BaseModel

from wingmate_common import internal_headers

PART_PAUSED_PATH = "/internal/parts/paused"
WEEK_CLOSED_PATH = "/internal/weeks/closed"
USER_PATH = "/internal/users/{user_id}"
LATEST_PATH = "/internal/users/{user_id}/latest"
CARD_PREFS_PATH = "/internal/users/{user_id}/card-prefs"
JOURNEY_PATH = "/internal/users/{user_id}/journey"
WEEK_PATH = "/internal/users/{user_id}/weeks/{week_id}"
TASK_PATH = "/internal/weeks/{week_id}/task"
PROGRESS_EMAIL_PATH = "/internal/users/{user_id}/progress-email"
REQUEST_TIMEOUT_SECONDS = 5.0


class InsightUnavailable(Exception):
    """insight-service could not be reached, or refused the request."""


class InsightTask(BaseModel):
    text: str
    status: Literal["open", "done", "skipped"]


class InsightWeek(BaseModel):
    """What insight-service holds for one week: feeling ids (closed list), topics, task or None."""

    week_id: uuid.UUID
    feelings: list[str]
    topics: list[str]
    task: InsightTask | None


class InsightJourney(BaseModel):
    weeks: list[InsightWeek]


class InsightClient:
    def __init__(self, base_url: str, transport: httpx.BaseTransport | None = None) -> None:
        self._http = httpx.Client(
            base_url=base_url, timeout=REQUEST_TIMEOUT_SECONDS, transport=transport
        )

    def part_paused(self, *, user_id: uuid.UUID, part_id: uuid.UUID, week_id: uuid.UUID) -> None:
        response = self._http.post(
            PART_PAUSED_PATH,
            json={"user_id": str(user_id), "part_id": str(part_id), "week_id": str(week_id)},
            headers=internal_headers(),
        )
        response.raise_for_status()

    def week_closed(self, *, user_id: uuid.UUID, week_id: uuid.UUID) -> None:
        response = self._http.post(
            WEEK_CLOSED_PATH,
            json={"user_id": str(user_id), "week_id": str(week_id)},
            headers=internal_headers(),
        )
        response.raise_for_status()

    def delete_user(self, user_id: uuid.UUID, *, timeout_s: float) -> None:
        """Removes what insight-service holds for the user. Unknown users are a 204 too."""
        self._call("DELETE", USER_PATH.format(user_id=user_id), timeout_s=timeout_s)

    def journey(self, user_id: uuid.UUID, *, timeout_s: float) -> InsightJourney:
        """Per week: the feelings, the topics and the task. Any failure, or an answer that is not
        the journey's shape, raises InsightUnavailable."""
        response = self._call("GET", JOURNEY_PATH.format(user_id=user_id), timeout_s=timeout_s)
        try:
            return InsightJourney.model_validate(response.json())
        except ValueError as exc:  # pydantic's ValidationError, and a body that is not JSON
            raise InsightUnavailable(
                "insight-service answered something other than the journey"
            ) from exc

    def delete_week(self, user_id: uuid.UUID, week_id: uuid.UUID, *, timeout_s: float) -> None:
        """Removes one week's summaries and task. An unknown week is a 204 too."""
        self._call(
            "DELETE", WEEK_PATH.format(user_id=user_id, week_id=week_id), timeout_s=timeout_s
        )

    def latest(self, user_id: uuid.UUID, *, timeout_s: float) -> dict[str, Any]:
        """What the next talk may start from: {"part": {...} | None, "task": {...} | None}.

        Short timeout: the caller waits for it before the first reply of a part. Any failure raises
        InsightUnavailable, and the caller goes on without it.
        """
        response = self._call("GET", LATEST_PATH.format(user_id=user_id), timeout_s=timeout_s)
        body = response.json()
        if not isinstance(body, dict):
            raise InsightUnavailable("insight-service answered something other than an object")
        return body

    def card_prefs(self, user_id: uuid.UUID, *, timeout_s: float) -> dict[str, Any]:
        """The user's own helped and not-helped cards: {"helped": [...], "not_helped": [...]}.
        Same short timeout and failure rule as latest."""
        response = self._call("GET", CARD_PREFS_PATH.format(user_id=user_id), timeout_s=timeout_s)
        body = response.json()
        if not isinstance(body, dict):
            raise InsightUnavailable("insight-service answered something other than an object")
        return body

    def report_task(
        self,
        *,
        week_id: uuid.UUID,
        status: Literal["done", "skipped"],
        user_report: str | None,
        timeout_s: float = REQUEST_TIMEOUT_SECONDS,
    ) -> None:
        """How the week's task went, as the user said it. Best effort: the caller logs a failure."""
        self._call(
            "PATCH",
            TASK_PATH.format(week_id=week_id),
            timeout_s=timeout_s,
            json={"status": status, "user_report": user_report},
        )

    def progress_email(
        self, user_id: uuid.UUID, *, timeout_s: float = REQUEST_TIMEOUT_SECONDS
    ) -> None:
        """Asks insight-service to build and send the progress email now. It answers 202 at once;
        the email is sent after that. A failure raises InsightUnavailable."""
        self._call("POST", PROGRESS_EMAIL_PATH.format(user_id=user_id), timeout_s=timeout_s)

    def _call(self, method: str, path: str, *, timeout_s: float, **kwargs: Any) -> httpx.Response:
        try:
            response = self._http.request(
                method, path, headers=internal_headers(), timeout=timeout_s, **kwargs
            )
        except httpx.TransportError as exc:
            raise InsightUnavailable(type(exc).__name__) from exc
        if not response.is_success:
            raise InsightUnavailable(f"insight-service answered {response.status_code}")
        return response
