"""Stand-ins for session-service, Bedrock and Langfuse: no network, and each records what it got.

Synthetic data only (persona "Noa"). The card titles and texts are made up.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from app.model import ModelReply, ModelUsage, SummaryDraft, SummaryModelError
from app.progress_text import ProgressTextError
from app.session_client import (
    ClosedWeek,
    FactIn,
    PartTranscript,
    PausedPart,
    ReminderCandidate,
    SessionUnavailable,
)


class FakeSessionClient:
    """Serves the transcripts, parts and weeks that tests set. An unknown part is unavailable.

    on_transcript, when a test sets it, runs once right after the next transcript is read: that is
    how a test puts something (a delete, say) in the middle of a summary.
    """

    def __init__(self) -> None:
        self.transcripts: dict[uuid.UUID, PartTranscript] = {}
        self.paused: list[PausedPart] = []
        self.closed: list[ClosedWeek] = []
        self.transcript_calls: list[uuid.UUID] = []
        self.paused_since: list[datetime | None] = []
        self.memory_writes: list[FactIn] = []
        self.memory_error: Exception | None = None
        self.paused_error: Exception | None = None
        self.on_transcript: Callable[[], None] | None = None
        self.candidates: list[ReminderCandidate] = []  # the users who turned reminders on
        self.emails: dict[uuid.UUID, str] = {}  # their addresses, read only at send time
        self.candidates_error: Exception | None = None
        self.email_error: Exception | None = None
        self.email_requests: list[uuid.UUID] = []
        self.purposes: list[str] = []

    def transcript(self, part_id: uuid.UUID) -> PartTranscript:
        self.transcript_calls.append(part_id)
        if part_id not in self.transcripts:
            raise SessionUnavailable("no transcript for this part")
        found = self.transcripts[part_id]
        if self.on_transcript is not None:
            hook, self.on_transcript = self.on_transcript, None
            hook()
        return found

    def paused_parts(
        self, since: datetime | None = None, week_id: uuid.UUID | None = None
    ) -> list[PausedPart]:
        self.paused_since.append(since)
        if self.paused_error is not None:
            raise self.paused_error
        return [part for part in self.paused if week_id is None or part.week_id == week_id]

    def closed_weeks(self, since: datetime) -> list[ClosedWeek]:
        return list(self.closed)

    def reminder_candidates(self) -> list[ReminderCandidate]:
        if self.candidates_error is not None:
            raise self.candidates_error
        return list(self.candidates)

    def user_email(self, user_id: uuid.UUID, purpose: str = "reminder") -> str | None:
        self.email_requests.append(user_id)
        self.purposes.append(purpose)
        if self.email_error is not None:
            raise self.email_error
        return self.emails.get(user_id)

    def write_facts(self, user_id: uuid.UUID, facts: list[FactIn]) -> None:
        if self.memory_error is not None:
            raise self.memory_error
        self.memory_writes.extend(facts)


class FakeSummaryModel:
    """Answers with the draft a test sets, or raises the error it set. Every prompt is recorded."""

    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.draft = SummaryDraft(topics="", feelings=[], helped_cards=[], user_tips=[])
        self.usage = ModelUsage(input_tokens=120, output_tokens=40)
        self.error: Exception | None = None

    def answer(self, draft: SummaryDraft) -> None:
        self.draft, self.error = draft, None

    def fail(self, error: Exception | None = None) -> None:
        self.error = error or SummaryModelError("synthetic model failure")

    def summarize(self, prompt: str) -> ModelReply:
        self.prompts.append(prompt)
        if self.error is not None:
            raise self.error
        return ModelReply(draft=self.draft, usage=self.usage)


class FakeTextModel:
    """Answers the progress texts a test sets (a dict of key to text), or raises the error it set.
    Every call is recorded with the keys it was asked for."""

    def __init__(self) -> None:
        self.answer: dict[str, Any] | None = None
        self.error: Exception | None = None
        self.calls: list[tuple[str, tuple[str, ...]]] = []

    def write(self, prompt: str, keys: tuple[str, ...]) -> dict[str, Any]:
        self.calls.append((prompt, keys))
        if self.error is not None:
            raise self.error
        if self.answer is None:
            raise ProgressTextError("no answer set")
        return dict(self.answer)


class FakeProgressTracer:
    """Records the progress email's trace calls (the pass flag and the reason code only)."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def record(self, **counts: Any) -> None:
        self.calls.append(counts)


class FakeTracer:
    """Records every call to the tracer, so a test can check what it was given."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def record(self, **counts: Any) -> None:
        self.calls.append(counts)
