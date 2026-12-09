"""The heartbeat: a background loop that fills in what is missing.

Each tick looks back over the window (14 days) at session-service, and does two things:
- every paused or closed part with no summary is summarized;
- every week closed in the window with no week summary is closed (see app.weeks).
A deleted user's parts and weeks are skipped (their outcome is "deleted", and nothing is asked of
session-service for them). A failure of one part or week does not stop the tick, and a failed tick
does not stop the loop.
With reminders given, the tick also runs the email reminders (app.reminders), after the parts and
weeks. A failure there is logged and does not stop the tick.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from app.progress_email import ProgressEmails
from app.reminders import Reminders
from app.session_client import SessionClient, SessionUnavailable
from app.summaries import SummaryService
from app.weeks import WeekService

logger = logging.getLogger(__name__)


class Heartbeat:
    def __init__(
        self,
        *,
        summaries: SummaryService,
        weeks: WeekService,
        sessions: SessionClient,
        clock: Callable[[], datetime],
        window: timedelta,
        reminders: Reminders | None = None,
        progress: ProgressEmails | None = None,
    ) -> None:
        self._summaries = summaries
        self._weeks = weeks
        self._sessions = sessions
        self._clock = clock
        self._window = window
        self._reminders = reminders
        self._progress = progress

    def tick(self) -> dict[str, Any]:
        """One pass. Raises when session-service cannot list the parts or the weeks."""
        since = self._clock() - self._window
        parts = {"saved": 0, "skipped": 0, "already": 0, "deleted": 0, "failed": 0}
        for part in self._sessions.paused_parts(since=since):
            try:
                outcome = self._summaries.summarize(
                    user_id=part.user_id, part_id=part.part_id, week_id=part.week_id
                )
            except Exception as exc:
                parts["failed"] += 1
                logger.warning("heartbeat: a part was not summarized (%s)", type(exc).__name__)
                continue
            parts[outcome.value] += 1
        weeks = {"saved": 0, "already": 0, "deleted": 0, "failed": 0}
        for week in self._sessions.closed_weeks(since):
            try:
                outcome = self._weeks.close(user_id=week.user_id, week_id=week.week_id)
            except Exception as exc:
                weeks["failed"] += 1
                logger.warning("heartbeat: a week was not closed (%s)", type(exc).__name__)
                continue
            weeks[outcome.value] += 1
        counts: dict[str, Any] = {"parts": parts, "weeks": weeks}
        if self._reminders is not None:
            counts["reminders"] = _remind(self._reminders)
        if self._progress is not None:
            counts["progress"] = _retry_progress(self._progress)
        return counts

    def beat(self) -> None:
        """A tick that logs its failure instead of raising, so the loop goes on."""
        try:
            counts = self.tick()
        except Exception as exc:
            logger.warning("heartbeat tick failed (%s)", type(exc).__name__)
            return
        logger.info("heartbeat tick: %s", counts)


def _remind(reminders: Reminders) -> dict[str, int]:
    """The email reminders of this pass. Their failure is logged; the rest of the tick stands."""
    try:
        return reminders.run()
    except SessionUnavailable as exc:
        logger.warning("reminders were not run: session-service unavailable (%s)", exc)
    except Exception as exc:
        logger.warning("reminders were not run (%s)", type(exc).__name__)
    return {"error": 1}


def _retry_progress(progress: ProgressEmails) -> dict[str, int]:
    """Sends the progress emails still pending. A failure is logged; the tick goes on."""
    try:
        return progress.retry_pending()
    except Exception as exc:
        logger.warning("progress emails were not retried (%s)", type(exc).__name__)
    return {"error": 1}


def run_heartbeat(heartbeat: Heartbeat, stop: threading.Event, interval_s: float) -> None:
    """Beats every interval_s until stop is set."""
    while not stop.wait(interval_s):
        heartbeat.beat()
