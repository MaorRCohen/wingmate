"""Sends session events to insight-service's /internal API. Every call carries the internal token.

Callers decide what a failure means: the budget treats a failed notice as non-fatal.
"""

from __future__ import annotations

import uuid

import httpx

from wingmate_common import internal_headers

PART_PAUSED_PATH = "/internal/parts/paused"
WEEK_CLOSED_PATH = "/internal/weeks/closed"
REQUEST_TIMEOUT_SECONDS = 5.0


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
