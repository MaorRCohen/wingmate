"""Langfuse for summaries: counts only, and the same allowlist masking as session-service.

The Langfuse client is a fake that records what it is given. Synthetic data only (persona "Noa").
"""

import json
from typing import Any

from app.progress_text import REASON_MAX_TOKENS
from app.tracing import (
    ALLOWED_KEYS,
    REDACTED,
    ProgressTracing,
    ReminderTracing,
    SummaryTracing,
    mask_otel_spans,
)
from langfuse.types import MaskOtelSpansParams, OtelSpanData, OtelSpanIdentifier


class FakeLangfuse:
    def __init__(self) -> None:
        self.observations: list[dict[str, Any]] = []
        self.scores: list[dict[str, Any]] = []

    def create_trace_id(self) -> str:
        return "a" * 32

    def start_observation(self, **kwargs: Any) -> "FakeObservation":
        self.observations.append(kwargs)
        return FakeObservation()

    def create_score(self, **kwargs: Any) -> None:
        self.scores.append(kwargs)


class FakeObservation:
    def end(self) -> None:
        pass


def counts(**overrides: Any) -> dict[str, Any]:
    base = {
        "feelings": 2,
        "helped": 1,
        "not_helped": 2,
        "tips": 1,
        "skipped_llm": False,
        "latency_ms": 840,
        "input_tokens": 120,
        "output_tokens": 40,
    }
    return {**base, **overrides}


def test_a_summary_is_recorded_with_counts_and_tokens_only():
    fake = FakeLangfuse()
    tracing = SummaryTracing(fake, model_id="us.anthropic.claude-haiku-5-5")

    tracing.record(**counts())

    (observation,) = fake.observations
    assert observation["as_type"] == "generation"
    assert observation["metadata"] == {
        "feelings": 2,
        "helped_cards": 1,
        "not_helped_cards": 2,
        "user_tips": 1,
        "skipped_llm": False,
        "latency_ms": 840,
    }
    assert observation["usage_details"] == {"input": 120, "output": 40}
    assert observation["model"] == "us.anthropic.claude-haiku-5-5"
    assert "input" not in observation
    assert "output" not in observation


def test_a_skipped_summary_has_no_tokens_to_report():
    fake = FakeLangfuse()
    tracing = SummaryTracing(fake, model_id="us.anthropic.claude-haiku-5-5")

    tracing.record(**counts(skipped_llm=True, input_tokens=None, output_tokens=None))

    (observation,) = fake.observations
    assert observation["metadata"]["skipped_llm"] is True
    assert observation["usage_details"] == {}


def test_without_a_client_nothing_is_sent():
    SummaryTracing(None, model_id="us.anthropic.claude-haiku-5-5").record(**counts())


def test_an_attribute_outside_the_allowlist_is_redacted():
    identifier = OtelSpanIdentifier(trace_id="a" * 32, span_id="b" * 16)
    span = OtelSpanData(
        trace_id="a" * 32,
        span_id="b" * 16,
        parent_span_id=None,
        name="part_summary",
        instrumentation_scope_name="langfuse-sdk",
        instrumentation_scope_version=None,
        attributes={
            "langfuse.observation.input": "Synthetic text of the part",
            "langfuse.observation.metadata.feelings": "2",
        },
        resource_attributes={},
    )

    result = mask_otel_spans(params=MaskOtelSpansParams(spans={identifier: span}))

    assert result.span_patches[identifier].set_attributes == {
        "langfuse.observation.input": REDACTED
    }
    assert "langfuse.observation.metadata.feelings" in ALLOWED_KEYS


def test_a_reminder_pass_is_recorded_with_its_three_counts_only():
    fake = FakeLangfuse()

    ReminderTracing(fake).record(sent=2, skipped=1, failed=0)

    (observation,) = fake.observations
    assert observation["as_type"] == "span"
    assert observation["name"] == "email_reminders"
    assert observation["metadata"] == {"sent": 2, "skipped": 1, "failed": 0}


def test_the_reminder_counts_are_on_the_masking_allowlist():
    for key in ("sent", "skipped", "failed"):
        assert f"langfuse.observation.metadata.{key}" in ALLOWED_KEYS


def test_reminder_tracing_without_a_client_does_nothing():
    ReminderTracing(None).record(sent=1, skipped=0, failed=0)  # no error, nothing sent


def test_a_progress_email_is_recorded_with_the_pass_flag_and_the_reason_code_only():
    fake = FakeLangfuse()

    ProgressTracing(fake).record(text_passed=False, reason=REASON_MAX_TOKENS)

    (observation,) = fake.observations
    assert observation["name"] == "progress_email"
    assert observation["metadata"] == {
        "progress_text_passed": False,
        "progress_text_reason": "max_tokens",
    }


REASON_ATTRIBUTE = "langfuse.observation.metadata.progress_text_reason"


def test_the_mask_keeps_the_progress_text_reason_and_redacts_other_keys():
    identifier = OtelSpanIdentifier(trace_id="a" * 32, span_id="b" * 16)
    span = OtelSpanData(
        trace_id="a" * 32,
        span_id="b" * 16,
        parent_span_id=None,
        name="progress_email",
        instrumentation_scope_name="langfuse-sdk",
        instrumentation_scope_version=None,
        attributes={
            REASON_ATTRIBUTE: json.dumps("max_tokens"),
            "langfuse.observation.metadata.progress_text_body": json.dumps("synthetic text"),
        },
        resource_attributes={},
    )

    result = mask_otel_spans(params=MaskOtelSpansParams(spans={identifier: span}))

    changed = result.span_patches[identifier].set_attributes
    assert REASON_ATTRIBUTE in ALLOWED_KEYS
    assert REASON_ATTRIBUTE not in changed
    assert changed == {"langfuse.observation.metadata.progress_text_body": json.dumps(REDACTED)}


def test_the_progress_tracing_without_a_client_does_nothing():
    ProgressTracing(None).record(text_passed=True, reason="ok")  # no error, nothing sent
