"""Email reminders: when one is due, how often it may go, and how it is sent.

The rules (decided in docs/judgment-log.md, 12-07):
- Due when 24 hours have passed since the user's last conversation, or since registration when she
  never talked; or when her week resets within the next 24 hours.
- Only when she has at least 10 minutes left this week.
- At most 2 reminders per week window, and at least 48 hours apart.
- After reminders that went unanswered: 2 in a row, the next comes after 14 days; 3 or more in a
  row, after 30 days. A reminder is unanswered when no conversation came after it. Any conversation
  resets this, because the reminders counted are the ones sent after her last conversation.
- Sent only between 18:00 and 20:00 in Asia/Jerusalem. A reminder decided outside that window waits
  as pending and is sent in the next window.
- A failed send is retried on the next pass, up to 3 attempts; after that the row is failed.

Two steps run on every pass of the heartbeat (hourly):
1. Queue: for each user who turned reminders on, if a reminder is due and the rules allow it, one
   pending row is written (unless the user already has a pending one or the day's row exists).
2. Send: in the send window only, each pending row is checked against the rules as they are at
   that moment, the address is read from session-service, and the email is sent.

The address is never stored here, and never logged. A deleted user's rows are removed with the user
(app.tombstone), and no row is written for a deleted user (write_unless_deleted).
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db import EmailOutbox
from app.mailer import MailError, Mailer
from app.reminder_text import SUBJECT, body_for
from app.session_client import ReminderCandidate, SessionClient, SessionUnavailable
from app.tombstone import Write, user_is_deleted, write_unless_deleted

logger = logging.getLogger(__name__)

KIND = "reminder"
ZONE = ZoneInfo("Asia/Jerusalem")
SEND_HOURS = range(18, 20)  # 18:00 up to 20:00 local
MINIMUM_MINUTES_LEFT = 10
QUIET_AFTER = timedelta(hours=24)
RESET_SOON = timedelta(hours=24)
WEEK = timedelta(days=7)
MAX_PER_WEEK = 2
MIN_GAP = timedelta(hours=48)
MAX_ATTEMPTS = 3


class ReminderTracer(Protocol):
    def record(self, *, sent: int, skipped: int, failed: int) -> None: ...


def backoff_after(unanswered: int) -> timedelta:
    """How long to wait after the last reminder, given how many in a row went unanswered."""
    if unanswered >= 3:
        return timedelta(days=30)
    if unanswered == 2:
        return timedelta(days=14)
    return MIN_GAP


def is_due(candidate: ReminderCandidate, now: datetime) -> bool:
    """One of the three triggers: quiet for 24 hours, or the week resets within 24 hours."""
    quiet_since = candidate.registered_at
    if candidate.last_conversation_at is not None:
        quiet_since = candidate.last_conversation_at
    if now - quiet_since >= QUIET_AFTER:
        return True
    until_reset = candidate.next_reset_at - now
    return timedelta(0) < until_reset <= RESET_SOON


def unanswered(sent_at: Sequence[datetime], last_conversation_at: datetime | None) -> int:
    """The reminders sent after her last conversation. One sent before it was answered by it."""
    if last_conversation_at is None:
        return len(sent_at)
    return sum(1 for at in sent_at if at > last_conversation_at)


def may_remind(candidate: ReminderCandidate, sent_at: Sequence[datetime], now: datetime) -> bool:
    """Every rule except 'no other reminder is pending', which the queue step checks."""
    if candidate.minutes_left < MINIMUM_MINUTES_LEFT:
        return False
    if not is_due(candidate, now):
        return False
    if sent_at:
        wait = backoff_after(unanswered(sent_at, candidate.last_conversation_at))
        if now - max(sent_at) < wait:
            return False
    week_start = candidate.next_reset_at - WEEK
    if sum(1 for at in sent_at if at >= week_start) >= MAX_PER_WEEK:
        return False
    return True


def in_send_window(now: datetime) -> bool:
    return now.astimezone(ZONE).hour in SEND_HOURS


def day_key(now: datetime) -> str:
    """The local day a reminder is decided on: the period of its unique key."""
    return now.astimezone(ZONE).date().isoformat()


@dataclass(frozen=True)
class _History:
    sent_at: list[datetime]  # reminders sent, oldest first
    total: int  # reminder rows of any status: the text rotates on it
    pending: bool


@dataclass(frozen=True)
class _Queued:
    id: uuid.UUID
    user_id: uuid.UUID
    created_at: datetime
    body_text: str
    attempts: int


class Reminders:
    def __init__(
        self,
        *,
        engine: Engine,
        sessions: SessionClient,
        mailer: Mailer,
        clock: Callable[[], datetime],
        tracer: ReminderTracer,
    ) -> None:
        self._engine = engine
        self._sessions = sessions
        self._mailer = mailer
        self._clock = clock
        self._tracer = tracer

    def run(self) -> dict[str, int]:
        """One pass. Raises when session-service cannot list the candidates (nothing is queued)."""
        now = self._clock()
        candidates = self._sessions.reminder_candidates()
        counts = {"queued": 0, "sent": 0, "skipped": 0, "failed": 0}
        for candidate in candidates:
            if self._queue(candidate, now):
                counts["queued"] += 1
        if in_send_window(now):
            self._send_pending({c.user_id: c for c in candidates}, now, counts)
        if counts["sent"] or counts["skipped"] or counts["failed"]:
            self._tracer.record(
                sent=counts["sent"], skipped=counts["skipped"], failed=counts["failed"]
            )
        return counts

    def _queue(self, candidate: ReminderCandidate, now: datetime) -> bool:
        history = self._history(candidate.user_id)
        if history.pending or not may_remind(candidate, history.sent_at, now):
            return False
        row = (
            insert(EmailOutbox)
            .values(
                id=uuid.uuid4(),
                user_id=candidate.user_id,
                kind=KIND,
                period_key=day_key(now),
                status="pending",
                attempts=0,
                body_text=body_for(history.total),
                created_at=now,
                sent_at=None,
            )
            .on_conflict_do_nothing(index_elements=["user_id", "kind", "period_key"])
            .returning(EmailOutbox.id)
        )
        return write_unless_deleted(self._engine, candidate.user_id, row) is Write.INSERTED

    def _send_pending(
        self,
        candidates: dict[uuid.UUID, ReminderCandidate],
        now: datetime,
        counts: dict[str, int],
    ) -> None:
        for queued in self._pending():
            candidate = candidates.get(queued.user_id)
            if candidate is None or not may_remind(
                candidate, self._history(queued.user_id).sent_at, now
            ):
                self._write(queued.id, status="skipped", attempts=queued.attempts, sent_at=None)
                counts["skipped"] += 1
                continue
            if user_is_deleted(self._engine, queued.user_id):
                continue  # the row goes with the user's delete; nothing is sent
            try:
                address = self._sessions.user_email(queued.user_id, purpose=KIND)
            except SessionUnavailable as exc:
                self._attempt_failed(queued, type(exc).__name__, counts)
                continue
            if address is None:
                self._write(queued.id, status="skipped", attempts=queued.attempts, sent_at=None)
                counts["skipped"] += 1
                continue
            try:
                self._mailer.send(to=address, subject=SUBJECT, body_text=queued.body_text)
            except MailError as exc:
                self._attempt_failed(queued, str(exc), counts)
                continue
            self._write(queued.id, status="sent", attempts=queued.attempts + 1, sent_at=now)
            counts["sent"] += 1

    def _attempt_failed(self, queued: _Queued, reason: str, counts: dict[str, int]) -> None:
        attempts = queued.attempts + 1
        status = "failed" if attempts >= MAX_ATTEMPTS else "pending"
        logger.warning("reminder attempt %d did not send (%s)", attempts, reason)
        self._write(queued.id, status=status, attempts=attempts, sent_at=None)
        if status == "failed":
            counts["failed"] += 1

    def _history(self, user_id: uuid.UUID) -> _History:
        with Session(self._engine) as session:
            rows = session.execute(
                select(EmailOutbox.status, EmailOutbox.sent_at).where(
                    EmailOutbox.user_id == user_id, EmailOutbox.kind == KIND
                )
            ).all()
        sent = sorted(row.sent_at for row in rows if row.status == "sent" and row.sent_at)
        return _History(
            sent_at=sent,
            total=len(rows),
            pending=any(row.status == "pending" for row in rows),
        )

    def _pending(self) -> list[_Queued]:
        with Session(self._engine) as session:
            rows = session.execute(
                select(
                    EmailOutbox.id,
                    EmailOutbox.user_id,
                    EmailOutbox.created_at,
                    EmailOutbox.body_text,
                    EmailOutbox.attempts,
                )
                .where(EmailOutbox.kind == KIND, EmailOutbox.status == "pending")
                .order_by(EmailOutbox.created_at, EmailOutbox.id)
            ).all()
        return [_Queued(*row) for row in rows]

    def _write(
        self, row_id: uuid.UUID, *, status: str, attempts: int, sent_at: datetime | None
    ) -> None:
        with Session(self._engine) as session:
            session.execute(
                update(EmailOutbox)
                .where(EmailOutbox.id == row_id)
                .values(status=status, attempts=attempts, sent_at=sent_at)
            )
            session.commit()
