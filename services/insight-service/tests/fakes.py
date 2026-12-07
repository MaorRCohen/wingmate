"""Stand-ins for session-service, Bedrock and Langfuse: no network, and each records what it got.

Synthetic data only (persona "Noa"). The card titles and texts are made up.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.model import ModelReply, ModelUsage, SummaryDraft, SummaryModelError
from app.session_client import FactIn, PartTranscript, PausedPart, SessionUnavailable


class FakeSessionClient:
    """Serves the transcripts and paused parts that tests set. An unknown part is unavailable."""

    def __init__(self) -> None:
        self.transcripts: dict[uuid.UUID, PartTranscript] = {}
        self.paused: list[PausedPart] = []
        self.transcript_calls: list[uuid.UUID] = []
        self.paused_since: list[datetime] = []
        self.memory_writes: list[FactIn] = []
        self.memory_error: Exception | None = None
        self.paused_error: Exception | None = None

    def transcript(self, part_id: uuid.UUID) -> PartTranscript:
        self.transcript_calls.append(part_id)
        if part_id not in self.transcripts:
            raise SessionUnavailable("no transcript for this part")
        return self.transcripts[part_id]

    def paused_parts(self, since: datetime) -> list[PausedPart]:
        self.paused_since.append(since)
        if self.paused_error is not None:
            raise self.paused_error
        return list(self.paused)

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


class FakeTracer:
    """Records every call to the tracer, so a test can check what it was given."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def record(self, **counts: Any) -> None:
        self.calls.append(counts)
