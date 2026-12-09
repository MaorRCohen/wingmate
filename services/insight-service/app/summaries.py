"""Summarizing one paused part: read the transcript, ask the model, save the row, then remember.

The order is what keeps a part to one summary. A part that already has its row is left alone
(before any call). The row is inserted with ON CONFLICT DO NOTHING on part_id, so two summaries
of the same part cannot both be saved. Memory comes after the row: if it fails, the summary stays.

A deleted user is never written for: the check is made before the session call, and again in the
insert's own transaction (app.tombstone), so a delete that lands while the summary is in flight
leaves no row behind.

A failure before the insert (session-service unavailable, a transcript that belongs to another
user, the model failing) raises SummaryFailed and saves nothing. The heartbeat retries it.
"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db import PartSummary
from app.model import ModelReply, SummaryModel, SummaryModelError
from app.session_client import PartTranscript, SessionClient, SessionUnavailable
from app.summary import (
    MIN_USER_MESSAGES,
    Summary,
    build_prompt,
    checked_summary,
    cited_titles,
    memory_facts,
    skipped_summary,
    user_message_count,
)
from app.tombstone import Write, user_is_deleted, write_unless_deleted

logger = logging.getLogger(__name__)

MEMORY_BATCH = 20  # session-service accepts at most 20 facts in one write


class Outcome(StrEnum):
    SAVED = "saved"  # the model made the summary
    SKIPPED = "skipped"  # a short part: saved with skipped_llm, no model call
    ALREADY = "already"  # this part already has its summary: nothing was done
    DELETED = "deleted"  # the user is deleted: nothing was done


class SummaryFailed(Exception):
    """The summary could not be made. Nothing was saved; a later attempt may save it."""


class Tracer(Protocol):
    """What a summary reports: counts only, never text. The real one: app.tracing.SummaryTracing."""

    def record(self, **counts: Any) -> None: ...


class SummaryService:
    def __init__(
        self,
        *,
        engine: Engine,
        sessions: SessionClient,
        model: SummaryModel,
        tracer: Tracer,
        clock: Callable[[], datetime],
    ) -> None:
        self._engine = engine
        self._sessions = sessions
        self._model = model
        self._tracer = tracer
        self._clock = clock

    def summarize(self, *, user_id: uuid.UUID, part_id: uuid.UUID, week_id: uuid.UUID) -> Outcome:
        if user_is_deleted(self._engine, user_id):
            return Outcome.DELETED
        if self._has_summary(part_id):
            return Outcome.ALREADY
        transcript = self._read_transcript(part_id, user_id)
        messages = transcript.messages
        started = time.monotonic()
        reply: ModelReply | None = None
        if user_message_count(messages) < MIN_USER_MESSAGES:
            summary = skipped_summary(messages)
        else:
            summary, reply = self._ask_model(messages)
        latency_ms = int((time.monotonic() - started) * 1000)

        written = self._save(summary, user_id=user_id, part_id=part_id, week_id=week_id)
        if written is Write.DELETED:
            return Outcome.DELETED  # the user was deleted while the summary was in flight
        if written is Write.CONFLICT:
            return Outcome.ALREADY  # a concurrent summary of this part won the insert
        self._remember(summary, user_id=user_id, part_id=part_id, messages=messages)
        self._report(summary, latency_ms=latency_ms, reply=reply)
        return Outcome.SKIPPED if summary.skipped_llm else Outcome.SAVED

    def _has_summary(self, part_id: uuid.UUID) -> bool:
        with Session(self._engine) as session:
            return bool(session.scalar(select(exists().where(PartSummary.part_id == part_id))))

    def _read_transcript(self, part_id: uuid.UUID, user_id: uuid.UUID) -> PartTranscript:
        try:
            transcript = self._sessions.transcript(part_id)
        except SessionUnavailable as exc:
            raise SummaryFailed("the transcript could not be read") from exc
        if transcript.user_id != user_id:
            raise SummaryFailed("the transcript belongs to another user")
        return transcript

    def _ask_model(self, messages: list) -> tuple[Summary, ModelReply]:
        try:
            reply = self._model.summarize(build_prompt(messages))
        except SummaryModelError as exc:
            raise SummaryFailed("the model did not make a summary") from exc
        return checked_summary(reply.draft, messages), reply

    def _save(
        self,
        summary: Summary,
        *,
        user_id: uuid.UUID,
        part_id: uuid.UUID,
        week_id: uuid.UUID,
    ) -> Write:
        row = {
            "id": uuid.uuid4(),
            "part_id": part_id,
            "week_id": week_id,
            "user_id": user_id,
            "topics": summary.topics,
            "feelings": summary.feelings,
            "helped_cards": summary.helped_cards,
            "not_helped_cards": summary.not_helped_cards,
            "user_tips": summary.user_tips,
            "strengths": summary.strengths,
            "skipped_llm": summary.skipped_llm,
            "created_at": self._clock(),
        }
        # RETURNING the id: a conflict inserts nothing and returns no row, so a returned row means
        # this call saved the summary. (The driver's rowcount is not reliable for this statement.)
        statement = (
            insert(PartSummary)
            .values(**row)
            .on_conflict_do_nothing(index_elements=["part_id"])
            .returning(PartSummary.id)
        )
        return write_unless_deleted(self._engine, user_id, statement)

    def _remember(
        self,
        summary: Summary,
        *,
        user_id: uuid.UUID,
        part_id: uuid.UUID,
        messages: list,
    ) -> None:
        """Writes the facts to session-service's memory. A failure is logged; the summary stays."""
        facts = memory_facts(summary, cited_titles(messages), part_id)
        for start in range(0, len(facts), MEMORY_BATCH):
            try:
                self._sessions.write_facts(user_id, facts[start : start + MEMORY_BATCH])
            except Exception as exc:
                logger.warning("memory facts were not written (%s)", type(exc).__name__)
                return

    def _report(self, summary: Summary, *, latency_ms: int, reply: ModelReply | None) -> None:
        """Counts only, for the tracer. A tracer failure never undoes the summary."""
        try:
            self._tracer.record(
                feelings=len(summary.feelings),
                helped=len(summary.helped_cards),
                not_helped=len(summary.not_helped_cards),
                tips=len(summary.user_tips),
                skipped_llm=summary.skipped_llm,
                latency_ms=latency_ms,
                input_tokens=reply.usage.input_tokens if reply else None,
                output_tokens=reply.usage.output_tokens if reply else None,
            )
        except Exception as exc:
            logger.warning("the summary was not traced (%s)", type(exc).__name__)
