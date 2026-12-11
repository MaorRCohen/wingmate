"""The progress email: read the talks, build the report, write the text, store the row, send it.

Asked for by session-service (POST /internal/users/{id}/progress-email) after it has checked the
eligibility: four more talk weeks than the last progress email. Here the report covers the last four
talk weeks in insight's summaries, and the outbox key is the number of talk weeks at the time, so
one period can never get two emails (the unique key of email_outbox).

Order: the talks and tasks are read; the card titles come from session-service's transcripts (only
for the window's parts that have helped cards); the report and the texts are built; the row is
inserted (or the period's row is found and nothing else happens); then the email is sent at once,
outside the reminder window. A send that fails stays pending, and the heartbeat retries it, up to
MAX_ATTEMPTS, after which the row is failed.

The address is asked for at send time, from session-service, and is never stored or logged here.
A deleted user gets nothing (app.tombstone).
"""

from __future__ import annotations

import logging
import uuid
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db import EmailOutbox, PartSummary, WeekTask
from app.mailer import MailError, Mailer
from app.progress_report import (
    WINDOW_WEEKS,
    TalkFacts,
    TaskFacts,
    build_report,
    window_weeks,
)
from app.progress_render import SUBJECT, render
from app.progress_text import ProgressText, TextModel, compose, plan_for
from app.session_client import SessionClient, SessionUnavailable
from app.tombstone import Write, user_is_deleted, write_unless_deleted

logger = logging.getLogger(__name__)

KIND = "progress"
MAX_ATTEMPTS = 3


class Outcome(StrEnum):
    SENT = "sent"  # the email went out
    PENDING = "pending"  # the send failed; the heartbeat retries it
    SKIPPED = "skipped"  # no address at send time (consent gone): the row is skipped
    FAILED = "failed"  # every attempt failed
    ALREADY = "already"  # this period already has its row
    NOT_READY = "not_ready"  # fewer than four talk weeks in the summaries (yet)
    DELETED = "deleted"  # the user is deleted: nothing was done


class ProgressTracer(Protocol):
    def record(self, *, text_passed: bool, reason: str) -> None: ...


@dataclass(frozen=True)
class _Queued:
    id: uuid.UUID
    user_id: uuid.UUID
    body_text: str
    body_html: str | None
    attempts: int


class ProgressEmails:
    def __init__(
        self,
        *,
        engine: Engine,
        sessions: SessionClient,
        mailer: Mailer,
        model: TextModel | None,
        tracer: ProgressTracer,
        clock: Callable[[], datetime],
    ) -> None:
        self._engine = engine
        self._sessions = sessions
        self._mailer = mailer
        self._model = model
        self._tracer = tracer
        self._clock = clock

    def request(self, user_id: uuid.UUID) -> Outcome:
        """Builds and sends the progress email for the user's current period (see the docstring)."""
        if user_is_deleted(self._engine, user_id):
            return Outcome.DELETED
        talks, tasks = self._read(user_id)
        weeks_with_talks = len({talk.week_id for talk in talks})
        if weeks_with_talks < WINDOW_WEEKS:
            return Outcome.NOT_READY
        period = f"w{weeks_with_talks}"
        if self._has_row(user_id, period):
            return Outcome.ALREADY
        titles = self._card_titles(talks)
        report = build_report(talks, tasks, titles)
        if report is None:
            return Outcome.NOT_READY
        plan = plan_for(report)
        texts: ProgressText = compose(plan, self._model)
        self._tracer.record(text_passed=texts.passed, reason=texts.reason)
        rendered = render(report, texts.texts, plan)
        row_id = uuid.uuid4()
        written = self._store(row_id, user_id, period, rendered.text, rendered.html)
        if written is Write.DELETED:
            return Outcome.DELETED
        if written is Write.CONFLICT:
            return Outcome.ALREADY  # a concurrent request stored this period first
        return self._send(
            _Queued(
                id=row_id,
                user_id=user_id,
                body_text=rendered.text,
                body_html=rendered.html,
                attempts=0,
            )
        )

    def retry_pending(self) -> dict[str, int]:
        """Sends the progress emails still pending, whatever the time (the heartbeat runs this)."""
        counts: Counter[str] = Counter()
        for queued in self._pending():
            counts[self._send(queued).value] += 1
        return dict(counts)

    def _read(self, user_id: uuid.UUID) -> tuple[list[TalkFacts], list[TaskFacts]]:
        with Session(self._engine) as session:
            rows = session.scalars(
                select(PartSummary)
                .where(PartSummary.user_id == user_id)
                .order_by(PartSummary.created_at, PartSummary.id)
            ).all()
            task_rows = session.scalars(select(WeekTask).where(WeekTask.user_id == user_id)).all()
        talks = [
            TalkFacts(
                part_id=row.part_id,
                week_id=row.week_id,
                at=row.created_at,
                feelings=tuple(row.feelings),
                strengths=tuple(item["id"] for item in row.strengths),
                helped_cards=tuple(row.helped_cards),
                user_tips=tuple(row.user_tips),
            )
            for row in rows
        ]
        tasks = [
            TaskFacts(week_id=row.week_id, text=row.text, status=row.status) for row in task_rows
        ]
        return talks, tasks

    def _card_titles(self, talks: list[TalkFacts]) -> dict[int, str]:
        """The titles of the cards the window's talks found helpful. Read from session-service's
        transcripts (the summaries keep only the card ids). A transcript that cannot be read leaves
        its cards untitled, and they are left out of the email."""
        window = set(window_weeks(talks))
        titles: dict[int, str] = {}
        for talk in talks:
            if talk.week_id not in window or not talk.helped_cards:
                continue
            try:
                transcript = self._sessions.transcript(talk.part_id)
            except SessionUnavailable:
                logger.warning("progress email: a transcript could not be read for titles")
                continue
            for message in transcript.messages:
                for card in message.cited_cards:
                    titles.setdefault(card.card_id, card.title)
        return titles

    def _has_row(self, user_id: uuid.UUID, period: str) -> bool:
        with Session(self._engine) as session:
            return (
                session.scalar(
                    select(EmailOutbox.id).where(
                        EmailOutbox.user_id == user_id,
                        EmailOutbox.kind == KIND,
                        EmailOutbox.period_key == period,
                    )
                )
                is not None
            )

    def _store(
        self,
        row_id: uuid.UUID,
        user_id: uuid.UUID,
        period: str,
        body_text: str,
        body_html: str,
    ) -> Write:
        statement = (
            insert(EmailOutbox)
            .values(
                id=row_id,
                user_id=user_id,
                kind=KIND,
                period_key=period,
                status="pending",
                attempts=0,
                body_text=body_text,
                body_html=body_html,
                created_at=self._clock(),
                sent_at=None,
            )
            .on_conflict_do_nothing(index_elements=["user_id", "kind", "period_key"])
            .returning(EmailOutbox.id)
        )
        return write_unless_deleted(self._engine, user_id, statement)

    def _send(self, queued: _Queued) -> Outcome:
        """One attempt. The address is read now; a failure is counted, and the row is failed after
        MAX_ATTEMPTS attempts."""
        if user_is_deleted(self._engine, queued.user_id):
            return Outcome.DELETED
        try:
            address = self._sessions.user_email(queued.user_id, purpose=KIND)
        except SessionUnavailable as exc:
            return self._attempt_failed(queued, type(exc).__name__)
        if address is None:
            self._write(queued.id, status="skipped", attempts=queued.attempts, sent_at=None)
            return Outcome.SKIPPED
        try:
            self._mailer.send(
                to=address,
                subject=SUBJECT,
                body_text=queued.body_text,
                body_html=queued.body_html,
            )
        except MailError as exc:
            return self._attempt_failed(queued, str(exc))
        self._write(queued.id, status="sent", attempts=queued.attempts + 1, sent_at=self._clock())
        return Outcome.SENT

    def _attempt_failed(self, queued: _Queued, reason: str) -> Outcome:
        attempts = queued.attempts + 1
        logger.warning("progress email attempt %d did not send (%s)", attempts, reason)
        if attempts >= MAX_ATTEMPTS:
            self._write(queued.id, status="failed", attempts=attempts, sent_at=None)
            return Outcome.FAILED
        self._write(queued.id, status="pending", attempts=attempts, sent_at=None)
        return Outcome.PENDING

    def _pending(self) -> list[_Queued]:
        with Session(self._engine) as session:
            rows = session.execute(
                select(
                    EmailOutbox.id,
                    EmailOutbox.user_id,
                    EmailOutbox.body_text,
                    EmailOutbox.body_html,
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
