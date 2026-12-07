"""The heartbeat: a background loop that fills in the summaries that are missing.

Each tick asks session-service for the parts paused or closed in the last window (14 days), and
summarizes every one that has no summary yet. A part that fails does not stop the tick, and a tick
that fails does not stop the loop. Summaries that fail on a pause notice are picked up here.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import datetime, timedelta

from app.session_client import SessionClient
from app.summaries import Outcome, SummaryService

logger = logging.getLogger(__name__)


class Heartbeat:
    def __init__(
        self,
        *,
        summaries: SummaryService,
        sessions: SessionClient,
        clock: Callable[[], datetime],
        window: timedelta,
    ) -> None:
        self._summaries = summaries
        self._sessions = sessions
        self._clock = clock
        self._window = window

    def tick(self) -> dict[str, int]:
        """One pass. Raises when session-service cannot list the parts; a failed part is counted."""
        parts = self._sessions.paused_parts(self._clock() - self._window)
        counts = {outcome.value: 0 for outcome in Outcome}
        counts["failed"] = 0
        for part in parts:
            try:
                outcome = self._summaries.summarize(
                    user_id=part.user_id, part_id=part.part_id, week_id=part.week_id
                )
            except Exception as exc:
                counts["failed"] += 1
                logger.warning("heartbeat: a part was not summarized (%s)", type(exc).__name__)
                continue
            counts[outcome.value] += 1
        return counts

    def beat(self) -> None:
        """A tick that logs its failure instead of raising, so the loop goes on."""
        try:
            counts = self.tick()
        except Exception as exc:
            logger.warning("heartbeat tick failed (%s)", type(exc).__name__)
            return
        logger.info("heartbeat tick: %s", counts)


def run_heartbeat(heartbeat: Heartbeat, stop: threading.Event, interval_s: float) -> None:
    """Beats every interval_s until stop is set."""
    while not stop.wait(interval_s):
        heartbeat.beat()
