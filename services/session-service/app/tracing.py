"""Langfuse tracing for /chat: one trace per run, allowlist masking, and numeric scores.

Langfuse receives only what the allowlist lets through. Message text, replies and citations are not
on the list, so they leave as "[REDACTED]". Synthetic users (seed data only) are the exception:
their traces keep the content. Every trace has email addresses and phone numbers masked. If masking
raises, Langfuse drops the whole export batch (fail closed).

With no Langfuse keys, tracing is off: no client, no callback and no scores.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from langfuse import Langfuse, propagate_attributes
from langfuse.langchain import CallbackHandler
from langfuse.types import (
    MaskOtelSpansParams,
    MaskOtelSpansResult,
    OtelSpanIdentifier,
    OtelSpanPatch,
)
from opentelemetry.util.types import AttributeValue

from app.db import User
from app.safety.classifier import Level
from app.settings import Settings

logger = logging.getLogger(__name__)

REDACTED = "[REDACTED]"

# Span attributes that may leave the service as they are. Everything else becomes REDACTED.
# Built from the keys one fake /chat run produces (tests/test_tracing.py checks them), plus the
# non-content keys the SDK uses for model, usage, cost and latency. Status messages are not listed:
# they can carry error text.
ALLOWED_KEYS: frozenset[str] = frozenset(
    {
        # who and which week (ids only, never email)
        "user.id",
        "session.id",
        # span type and level
        "langfuse.observation.type",
        "langfuse.observation.level",
        # model id, parameters, token usage, cost, latency
        "langfuse.observation.model.name",
        "langfuse.observation.model.parameters",
        "langfuse.observation.usage_details",
        "langfuse.observation.cost_details",
        "langfuse.observation.completion_start_time",
        # our metadata
        "langfuse.observation.metadata.step",
        "langfuse.observation.metadata.risk_level",
        "langfuse.observation.metadata.n_sources",
        "langfuse.observation.metadata.cited_ids",
    }
)

# Langfuse stores metadata values JSON-encoded, so a replacement there has to be JSON too.
METADATA_PREFIXES = ("langfuse.trace.metadata.", "langfuse.observation.metadata.")

RISK_SCORES: dict[Level, int] = {
    Level.NONE: 0,
    Level.HISTORY: 1,
    Level.CURRENT: 2,
    Level.IMMINENT: 3,
}

# The evidence level of a cited research card as an ordered number. One score per response carries
# the weakest cited card. A level this map does not know (for example an old value) is ignored.
EVIDENCE_SCORES: dict[str, int] = {"high": 3, "medium": 2, "low": 1}

# RFC 5321 caps the local part at 64 characters. A longer one is matched in full only when no local
# character comes before it; elsewhere the match is capped at 64, which keeps the scan linear (an
# uncapped local part is quadratic on a long run).
EMAIL = re.compile(
    r"(?:(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]{65,}|[A-Za-z0-9._%+-]{1,64})"
    r"@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}"
)
# Israeli numbers: 0 plus 1-2 digits (02, 050, 054, ...) or +972, then 7 digits in groups. A match
# never touches a word character or a hyphen, so a UUID or a date is not mistaken for a number.
PHONE = re.compile(r"(?<![\w-])(?:\+972[-\s]?\d{1,2}|0\d{1,2})[-\s]?\d{3}[-\s]?\d{4}(?![\w-])")

# Trace ids of synthetic users' runs. Process-local: a restart forgets them, so their content is
# masked again. Seed users are few, so the set stays small.
_synthetic_trace_ids: set[str] = set()
_synthetic_lock = threading.Lock()


def register_synthetic_trace(trace_id: str) -> None:
    with _synthetic_lock:
        _synthetic_trace_ids.add(trace_id)


def is_synthetic_trace(trace_id: str) -> bool:
    with _synthetic_lock:
        return trace_id in _synthetic_trace_ids


def mask_text(text: str) -> str:
    """Replaces email addresses and phone numbers. Applies to every trace, synthetic or not."""
    return PHONE.sub(REDACTED, EMAIL.sub(REDACTED, text))


def _masked(key: str, value: AttributeValue, *, synthetic: bool) -> AttributeValue:
    if not synthetic and key not in ALLOWED_KEYS:
        return json.dumps(REDACTED) if key.startswith(METADATA_PREFIXES) else REDACTED
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, (tuple, list)):
        return tuple(mask_text(item) if isinstance(item, str) else item for item in value)
    return value


def mask_otel_spans(*, params: MaskOtelSpansParams) -> MaskOtelSpansResult:
    """Called by Langfuse once per export batch. Raising drops the whole batch (fail closed)."""
    try:
        patches: dict[OtelSpanIdentifier, OtelSpanPatch] = {}
        for identifier, span in params.spans.items():
            synthetic = is_synthetic_trace(span.trace_id)
            changed: dict[str, AttributeValue] = {}
            for key, value in span.attributes.items():
                masked = _masked(key, value, synthetic=synthetic)
                if masked != value:
                    changed[key] = masked
            if changed:
                patches[identifier] = OtelSpanPatch(set_attributes=changed)
        return MaskOtelSpansResult(span_patches=patches)
    except Exception as exc:
        # Only the exception type is logged: its message could contain user text.
        logger.warning(
            "Langfuse masking failed (%s): this export batch is dropped", type(exc).__name__
        )
        raise


@dataclass(frozen=True)
class ChatRun:
    """One /chat run. `callbacks` join the graph's run; scores are written to the run's trace."""

    callbacks: list[Any] = field(default_factory=list)
    trace_id: str | None = None
    user_id: str | None = None
    session_id: str | None = None
    client: Langfuse | None = None

    @contextmanager
    def attributes(self) -> Iterator[None]:
        """Puts the user id and session id (the week) on every span created inside."""
        if self.client is None:
            yield
            return
        with propagate_attributes(user_id=self.user_id, session_id=self.session_id):
            yield

    def score(self, name: str, value: int) -> None:
        if self.client is None or self.trace_id is None:
            return
        self.client.create_score(
            name=name, value=float(value), trace_id=self.trace_id, data_type="NUMERIC"
        )

    def label(self, name: str, value: str) -> None:
        """A categorical score, such as the depth of the reply (light or deep)."""
        if self.client is None or self.trace_id is None:
            return
        self.client.create_score(
            name=name, value=value, trace_id=self.trace_id, data_type="CATEGORICAL"
        )

    def record_cited_ids(self, cited_ids: list[str]) -> None:
        """The ids of the sources the reply cites, as metadata of a span in the trace."""
        if self.client is None or self.trace_id is None:
            return
        # Opened and ended at once: the span only carries the metadata, so it needs no body.
        with self.attributes():
            span = self.client.start_observation(
                trace_context={"trace_id": self.trace_id},
                name="citations",
                metadata={"cited_ids": cited_ids},
            )
            span.end()


class Tracing:
    """Langfuse for /chat. Built once at startup. Without a client it does nothing."""

    def __init__(self, client: Langfuse | None = None, public_key: str = "") -> None:
        self._client = client
        self._public_key = public_key

    @classmethod
    def from_settings(cls, settings: Settings) -> Tracing:
        if not (settings.langfuse_public_key and settings.langfuse_secret_key):
            return cls()
        client = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            base_url=settings.langfuse_host,
            mask_otel_spans=mask_otel_spans,
        )
        return cls(client, public_key=settings.langfuse_public_key)

    @property
    def enabled(self) -> bool:
        return self._client is not None

    def start_run(self, user: User, week_id: uuid.UUID) -> ChatRun:
        if self._client is None:
            return ChatRun()
        trace_id = self._client.create_trace_id()
        if user.is_synthetic:
            register_synthetic_trace(trace_id)  # before any span of this run exists
        handler = CallbackHandler(public_key=self._public_key, trace_context={"trace_id": trace_id})
        return ChatRun(
            callbacks=[handler],
            trace_id=trace_id,
            user_id=str(user.id),
            session_id=str(week_id),
            client=self._client,
        )
