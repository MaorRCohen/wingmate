"""Langfuse for part summaries: one generation per summary, with counts and token usage only.

Nothing here sends text. A summary's text, topics and tips never reach the tracer, because the
tracer is only given numbers and booleans. As a second line of defence, the export masks every span
attribute that is not on the allowlist (the same pattern as session-service's app/tracing.py): an
attribute outside it becomes "[REDACTED]". If masking raises, Langfuse drops the export batch.

With no Langfuse keys, tracing is off: no client, nothing sent.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from langfuse import Langfuse
from langfuse.types import (
    MaskOtelSpansParams,
    MaskOtelSpansResult,
    OtelSpanIdentifier,
    OtelSpanPatch,
)

from app.settings import Settings

logger = logging.getLogger(__name__)

REDACTED = "[REDACTED]"
METADATA_KEYS = (
    "feelings",
    "helped_cards",
    "not_helped_cards",
    "user_tips",
    "skipped_llm",
    "latency_ms",
    "sent",
    "skipped",
    "failed",
    "progress_text_passed",
    "progress_text_reason",
)
ALLOWED_KEYS: frozenset[str] = frozenset(
    {
        "langfuse.observation.type",
        "langfuse.observation.level",
        "langfuse.observation.model.name",
        "langfuse.observation.usage_details",
        *(f"langfuse.observation.metadata.{key}" for key in METADATA_KEYS),
    }
)
METADATA_PREFIXES = ("langfuse.trace.metadata.", "langfuse.observation.metadata.")


def mask_otel_spans(*, params: MaskOtelSpansParams) -> MaskOtelSpansResult:
    """Called by Langfuse once per export batch. Raising drops the whole batch (fail closed)."""
    try:
        patches: dict[OtelSpanIdentifier, OtelSpanPatch] = {}
        for identifier, span in params.spans.items():
            changed: dict[str, Any] = {}
            for key in span.attributes:
                if key in ALLOWED_KEYS:
                    continue
                changed[key] = (
                    json.dumps(REDACTED) if key.startswith(METADATA_PREFIXES) else REDACTED
                )
            if changed:
                patches[identifier] = OtelSpanPatch(set_attributes=changed)
        return MaskOtelSpansResult(span_patches=patches)
    except Exception as exc:
        # Only the exception type is logged: its message could contain text.
        logger.warning(
            "Langfuse masking failed (%s): this export batch is dropped", type(exc).__name__
        )
        raise


def langfuse_client(settings: Settings) -> Langfuse | None:
    """The Langfuse client, or None when either key is missing (tracing is off)."""
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return None
    return Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key,
        base_url=settings.langfuse_host,
        mask_otel_spans=mask_otel_spans,
    )


class SummaryTracing:
    """Records one summary. Without a client it does nothing."""

    def __init__(self, client: Langfuse | None, *, model_id: str) -> None:
        self._client = client
        self._model_id = model_id

    @classmethod
    def from_settings(cls, settings: Settings) -> SummaryTracing:
        return cls(langfuse_client(settings), model_id=settings.summary_model_id)

    def record(
        self,
        *,
        feelings: int,
        helped: int,
        not_helped: int,
        tips: int,
        skipped_llm: bool,
        latency_ms: int,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> None:
        if self._client is None:
            return
        usage: dict[str, int] = {}
        if input_tokens is not None:
            usage["input"] = input_tokens
        if output_tokens is not None:
            usage["output"] = output_tokens
        trace_id = self._client.create_trace_id()
        observation = self._client.start_observation(
            trace_context={"trace_id": trace_id},
            name="part_summary",
            as_type="generation",
            model=self._model_id,
            usage_details=usage,
            metadata={
                "feelings": feelings,
                "helped_cards": helped,
                "not_helped_cards": not_helped,
                "user_tips": tips,
                "skipped_llm": skipped_llm,
                "latency_ms": latency_ms,
            },
        )
        observation.end()


class ReminderTracing:
    """Records one reminder pass that sent, skipped or failed something: the three counts only."""

    def __init__(self, client: Langfuse | None) -> None:
        self._client = client

    @classmethod
    def from_settings(cls, settings: Settings) -> ReminderTracing:
        return cls(langfuse_client(settings))

    def record(self, *, sent: int, skipped: int, failed: int) -> None:
        if self._client is None:
            return
        trace_id = self._client.create_trace_id()
        observation = self._client.start_observation(
            trace_context={"trace_id": trace_id},
            name="email_reminders",
            as_type="span",
            metadata={"sent": sent, "skipped": skipped, "failed": failed},
        )
        observation.end()


class ProgressTracing:
    """Records one progress email: whether the model's text passed the check, and the reason code
    when it did not (a short word from app.progress_text, never text). The text, the numbers and
    the address are never sent."""

    def __init__(self, client: Langfuse | None) -> None:
        self._client = client

    @classmethod
    def from_settings(cls, settings: Settings) -> ProgressTracing:
        return cls(langfuse_client(settings))

    def record(self, *, text_passed: bool, reason: str) -> None:
        if self._client is None:
            return
        trace_id = self._client.create_trace_id()
        observation = self._client.start_observation(
            trace_context={"trace_id": trace_id},
            name="progress_email",
            as_type="span",
            metadata={"progress_text_passed": text_passed, "progress_text_reason": reason},
        )
        observation.end()
