"""Sends session events to insight-service's /internal API. Every call carries the internal token.

Callers decide what a failure means: the budget treats a failed notice as non-fatal.
"""

from __future__ import annotations

import uuid

import httpx

from wingmate_common import internal_headers

PART_PAUSED_PATH = "/internal/parts/paused"
WEEK_CLOSED_PATH = "/internal/weeks/closed"
USER_PATH = "/internal/users/{user_id}"
REQUEST_TIMEOUT_SECONDS = 5.0


class InsightUnavailable(Exception):
    """insight-service could not be reached, or refused the request."""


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
        try:
            response = self._http.delete(
                USER_PATH.format(user_id=user_id),
                headers=internal_headers(),
                timeout=timeout_s,
            )
        except httpx.TransportError as exc:
            raise InsightUnavailable(type(exc).__name__) from exc
        if not response.is_success:
            raise InsightUnavailable(f"insight-service answered {response.status_code}")
