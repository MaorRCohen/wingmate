"""Closing a week: every part of it gets a summary, then the week's summary and its task.

No model is used for the week itself. The week summary is the union of the parts' summaries. The
week's task is the agreed task of the latest part transcript that has one; if none has one, the
week gets no task row.

A week that already has its summary is left alone (week_id is unique), so a second close saves
nothing. A part that cannot be summarized stops the close (WeekFailed): nothing of the week is
written, and the heartbeat tries again. A deleted user is never written for (app.tombstone).
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db import PartSummary, WeekSummary, WeekTask
from app.session_client import PausedPart, SessionClient, SessionUnavailable
from app.summaries import Outcome, SummaryFailed, SummaryService
from app.summary import week_rollup
from app.tombstone import Write, user_is_deleted, write_unless_deleted

logger = logging.getLogger(__name__)


class WeekOutcome(StrEnum):
    SAVED = "saved"  # the week's summary (and its task, when there is one) was saved
    ALREADY = "already"  # the week already has its summary: nothing was done
    DELETED = "deleted"  # the user is deleted: nothing was done


class WeekFailed(Exception):
    """The week could not be closed yet. Nothing of the week was saved; the heartbeat retries."""


class WeekService:
    def __init__(
        self,
        *,
        engine: Engine,
        sessions: SessionClient,
        summaries: SummaryService,
        clock: Callable[[], datetime],
    ) -> None:
        self._engine = engine
        self._sessions = sessions
        self._summaries = summaries
        self._clock = clock

    def close(self, *, user_id: uuid.UUID, week_id: uuid.UUID) -> WeekOutcome:
        if user_is_deleted(self._engine, user_id):
            return WeekOutcome.DELETED
        if self._has_week_summary(week_id):
            return WeekOutcome.ALREADY
        parts = self._parts_of_week(user_id, week_id)
        for part in parts:
            try:
                outcome = self._summaries.summarize(
                    user_id=user_id, part_id=part.part_id, week_id=week_id
                )
            except SummaryFailed as exc:
                raise WeekFailed("a part of the week could not be summarized") from exc
            if outcome is Outcome.DELETED:
                return WeekOutcome.DELETED
        task = self._agreed_task(parts)
        rollup = week_rollup(self._part_summaries(user_id, week_id))
        now = self._clock()
        statements = [
            insert(WeekSummary)
            .values(
                id=uuid.uuid4(),
                week_id=week_id,
                user_id=user_id,
                feelings=rollup.feelings,
                helped_cards=rollup.helped_cards,
                not_helped_cards=rollup.not_helped_cards,
                created_at=now,
            )
            .on_conflict_do_nothing(index_elements=["week_id"])
            .returning(WeekSummary.id)
        ]
        if task is not None:
            statements.append(
                insert(WeekTask)
                .values(
                    id=uuid.uuid4(),
                    week_id=week_id,
                    user_id=user_id,
                    text=task,
                    status="open",
                    user_report=None,
                    created_at=now,
                )
                .on_conflict_do_nothing(index_elements=["week_id"])
                .returning(WeekTask.id)
            )
        written = write_unless_deleted(self._engine, user_id, *statements)
        if written is Write.DELETED:
            return WeekOutcome.DELETED
        if written is Write.CONFLICT:
            return WeekOutcome.ALREADY  # a concurrent close of this week won the insert
        return WeekOutcome.SAVED

    def _has_week_summary(self, week_id: uuid.UUID) -> bool:
        with Session(self._engine) as session:
            return bool(session.scalar(select(exists().where(WeekSummary.week_id == week_id))))

    def _parts_of_week(self, user_id: uuid.UUID, week_id: uuid.UUID) -> list[PausedPart]:
        try:
            parts = self._sessions.paused_parts(week_id=week_id)
        except SessionUnavailable as exc:
            raise WeekFailed("the parts of the week could not be listed") from exc
        if any(part.user_id != user_id for part in parts):
            raise WeekFailed("the week's parts belong to another user")
        return parts

    def _agreed_task(self, parts: list[PausedPart]) -> str | None:
        """The agreed task of the latest transcript of the week that has one. None when none has."""
        for part in reversed(parts):
            try:
                transcript = self._sessions.transcript(part.part_id)
            except SessionUnavailable as exc:
                raise WeekFailed("a transcript of the week could not be read") from exc
            task = (transcript.agreed_task or "").strip()
            if task:
                return task
        return None

    def _part_summaries(self, user_id: uuid.UUID, week_id: uuid.UUID) -> list[PartSummary]:
        with Session(self._engine) as session:
            return list(
                session.scalars(
                    select(PartSummary)
                    .where(PartSummary.week_id == week_id, PartSummary.user_id == user_id)
                    .order_by(PartSummary.created_at, PartSummary.id)
                )
            )
