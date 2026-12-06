"""Langfuse tracing for /chat: allowlist masking, synthetic users, scores, and the no-keys case.

Langfuse is never called over the network: spans go to an in-memory exporter and scores go to a
mock HTTP transport. Each test uses its own public key, because the SDK shares clients per key.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections.abc import Iterator
from typing import Any
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from langfuse import Langfuse
from langfuse.types import MaskOtelSpansParams, OtelSpanData, OtelSpanIdentifier
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app import tracing
from app.db import User
from app.depth import Depth
from app.factory import create_session_app
from app.knowledge_client import ResearchHit
from app.guardrail import Source
from app.listening import Reaction, Slot
from app.safety.classifier import Level
from app.settings import Settings
from app.tracing import ALLOWED_KEYS, REDACTED, Tracing, mask_otel_spans, mask_text
from fakes import FakeChatModel, FakeClassifier, FakeEmbeddings, FakeGuardrail, FakeKnowledge
from helpers import (
    NOA_EMAIL,
    NOA_PASSWORD,
    TEST_JWT_SECRET,
    FakeClock,
    send,
    signup,
    start_part,
    week_id_of_part,
)

REAL_MESSAGE = "Noa keeps a private diary about tea"
SYNTHETIC_MESSAGE = "Noa wrote noa@example.com and 050-1234567 about tea"
MODEL_REPLY = "Synthetic reply from the fake model."
CONTENT_KEYS = {"langfuse.observation.input", "langfuse.observation.output"}


@pytest.fixture
def public_key() -> str:
    return f"pk-lf-test-{uuid.uuid4().hex}"  # test value only; unique per test


@pytest.fixture
def exporter() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def score_requests() -> list[dict[str, Any]]:
    return []


@pytest.fixture
def langfuse_client(
    public_key: str, exporter: InMemorySpanExporter, score_requests: list[dict[str, Any]]
) -> Iterator[Langfuse]:
    def record_scores(request: httpx.Request) -> httpx.Response:
        score_requests.extend(json.loads(request.content))
        return httpx.Response(200, json={})

    client = Langfuse(
        public_key=public_key,
        secret_key="sk-lf-test-only",  # test value only
        base_url="https://langfuse.invalid",  # never reached: the transport below answers
        span_exporter=exporter,
        httpx_client=httpx.Client(transport=httpx.MockTransport(record_scores)),
        mask_otel_spans=mask_otel_spans,
    )
    yield client
    client.shutdown()


@pytest.fixture
def traced(
    engine: Engine,
    settings: Settings,
    clock: FakeClock,
    insight: Mock,
    knowledge: FakeKnowledge,
    llm: FakeChatModel,
    classifier: FakeClassifier,
    guardrail: FakeGuardrail,
    langfuse_client: Langfuse,
    public_key: str,
) -> Iterator[TestClient]:
    app = create_session_app(
        engine=engine,
        settings=settings,
        clock=clock,
        insight=insight,
        knowledge=knowledge,
        llm=llm,
        classifier=classifier,
        embeddings=FakeEmbeddings(),
        tracing=Tracing(langfuse_client, public_key=public_key),
        guardrail=guardrail,
    )
    with TestClient(app) as test_client:
        yield test_client


def flushed_spans(langfuse_client: Langfuse, exporter: InMemorySpanExporter) -> list[ReadableSpan]:
    langfuse_client.flush()  # sends the spans and the scores queued so far
    return list(exporter.get_finished_spans())


def attribute_values(spans: list[ReadableSpan]) -> list[str]:
    return [str(value) for span in spans for value in span.attributes.values()]


def mark_synthetic(engine: Engine, email: str) -> None:
    with Session(engine) as session:
        session.scalar(select(User).where(User.email == email)).is_synthetic = True
        session.commit()


def user_id_of(engine: Engine, email: str) -> uuid.UUID:
    with Session(engine) as session:
        return session.scalar(select(User.id).where(User.email == email))


def scores_for(score_requests: list[dict[str, Any]], trace_id: str) -> dict[str, Any]:
    return {item["name"]: item["value"] for item in score_requests if item["traceId"] == trace_id}


def trace_id_of(spans: list[ReadableSpan]) -> str:
    return f"{spans[0].context.trace_id:032x}"


def test_the_keys_one_fake_run_produces_include_the_content_and_the_ids(
    traced: TestClient, langfuse_client: Langfuse, exporter: InMemorySpanExporter
):
    signup(traced)
    part_id = start_part(traced)
    send(traced, part_id, REAL_MESSAGE)

    spans = flushed_spans(langfuse_client, exporter)
    keys = {key for span in spans for key in span.attributes}

    assert {"user.id", "session.id", "langfuse.observation.type"} <= keys
    assert CONTENT_KEYS <= keys  # the message is in the trace, so masking must catch it
    assert {"user.id", "session.id", "langfuse.observation.type"} <= ALLOWED_KEYS
    assert not CONTENT_KEYS & ALLOWED_KEYS


def test_a_real_users_message_text_never_leaves_the_service(
    traced: TestClient, langfuse_client: Langfuse, exporter: InMemorySpanExporter
):
    signup(traced)
    part_id = start_part(traced)
    send(traced, part_id, REAL_MESSAGE)

    values = attribute_values(flushed_spans(langfuse_client, exporter))

    assert values, "the run should have exported spans"
    assert not any("private diary" in value for value in values)
    assert not any(MODEL_REPLY in value for value in values)
    assert any(value == "[REDACTED]" for value in values)


def test_an_attribute_outside_the_allowlist_is_redacted():
    identifier = OtelSpanIdentifier(trace_id="a" * 32, span_id="b" * 16)
    span = OtelSpanData(
        trace_id="a" * 32,
        span_id="b" * 16,
        parent_span_id=None,
        name="respond",
        instrumentation_scope_name="langfuse-sdk",
        instrumentation_scope_version=None,
        attributes={
            "made.up.attribute": REAL_MESSAGE,
            "langfuse.observation.input": REAL_MESSAGE,
            "langfuse.observation.metadata.made_up": json.dumps(REAL_MESSAGE),
            "langfuse.observation.metadata.step": json.dumps("safety"),
            "user.id": "9b51e8be-540d-4246-b834-621c105979a5",
        },
        resource_attributes={},
    )

    result = mask_otel_spans(params=MaskOtelSpansParams(spans={identifier: span}))

    assert result.span_patches[identifier].set_attributes == {
        "made.up.attribute": "[REDACTED]",
        "langfuse.observation.input": "[REDACTED]",
        "langfuse.observation.metadata.made_up": json.dumps("[REDACTED]"),
    }


def test_a_synthetic_users_text_is_visible_but_email_and_phone_are_masked(
    traced: TestClient, engine: Engine, langfuse_client: Langfuse, exporter: InMemorySpanExporter
):
    signup(traced)
    mark_synthetic(engine, NOA_EMAIL)
    part_id = start_part(traced)
    send(traced, part_id, SYNTHETIC_MESSAGE)

    values = attribute_values(flushed_spans(langfuse_client, exporter))

    assert any("about tea" in value for value in values)
    assert not any("noa@example.com" in value for value in values)
    assert not any("050-1234567" in value for value in values)
    assert any("[REDACTED]" in value for value in values)


def test_no_span_carries_the_users_email_for_a_real_user(
    traced: TestClient, langfuse_client: Langfuse, exporter: InMemorySpanExporter
):
    signup(traced)
    part_id = start_part(traced)
    send(traced, part_id, REAL_MESSAGE)

    values = attribute_values(flushed_spans(langfuse_client, exporter))

    assert not any(NOA_EMAIL in value or "example.com" in value for value in values)


def test_the_trace_carries_the_user_uuid_and_the_week_id(
    traced: TestClient,
    engine: Engine,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
):
    signup(traced)
    part_id = start_part(traced)
    send(traced, part_id, REAL_MESSAGE)

    spans = flushed_spans(langfuse_client, exporter)

    assert {span.attributes.get("user.id") for span in spans} == {
        str(user_id_of(engine, NOA_EMAIL))
    }
    assert {span.attributes.get("session.id") for span in spans} == {
        str(week_id_of_part(traced, part_id))
    }


def test_a_safe_message_sends_its_scores_to_its_trace(
    traced: TestClient,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    score_requests: list[dict[str, Any]],
):
    signup(traced)
    part_id = start_part(traced)
    send(traced, part_id, REAL_MESSAGE)

    spans = flushed_spans(langfuse_client, exporter)

    assert scores_for(score_requests, trace_id_of(spans)) == {
        "risk_level": 0,
        "classifier_failed": 0,
        "stopped": 0,
        "has_citation": 0,
        "n_sources": 0,
        "guardrail_blocked": 0,
        "guardrail_failed": 0,
        "depth": "deep",
        "needs_library": 1,
        "no_help": 0,
        "listen_slots": 0,
        "early_solution": 0,
    }


def test_a_stop_sends_the_imminent_risk_and_stopped_scores(
    traced: TestClient,
    classifier: FakeClassifier,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    score_requests: list[dict[str, Any]],
):
    signup(traced)
    part_id = start_part(traced)
    classifier.answer(Level.IMMINENT)
    send(traced, part_id, "I have a plan and I will do it tonight.")

    spans = flushed_spans(langfuse_client, exporter)

    assert scores_for(score_requests, trace_id_of(spans)) == {
        "risk_level": 3,
        "classifier_failed": 0,
        "stopped": 1,
        "has_citation": 0,
        "n_sources": 0,
        "guardrail_blocked": 0,
        "guardrail_failed": 0,
        "depth": "deep",
        "needs_library": 1,
        "no_help": 0,
        "listen_slots": 0,
        "early_solution": 0,
    }


def test_a_cited_reply_sends_has_citation_n_sources_and_the_cited_ids(
    traced: TestClient,
    knowledge: FakeKnowledge,
    llm: FakeChatModel,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    score_requests: list[dict[str, Any]],
):
    signup(traced)
    part_id = start_part(traced)
    knowledge.research = [
        ResearchHit(
            id=4,
            title="Synthetic study four",
            url=None,
            evidence_level="high",
            chunk_text="Synthetic excerpt.",
            score=0.5,
        )
    ]
    llm.drafts = [{"text": "Early research suggests a walk helps [R1].", "cited_ids": ["R1"]}]
    send(traced, part_id, REAL_MESSAGE)

    spans = flushed_spans(langfuse_client, exporter)

    trace_id = trace_id_of(spans)
    assert scores_for(score_requests, trace_id) == {
        "risk_level": 0,
        "classifier_failed": 0,
        "stopped": 0,
        "has_citation": 1,
        "n_sources": 1,
        "guardrail_blocked": 0,
        "guardrail_failed": 0,
        "depth": "deep",
        "needs_library": 1,
        "evidence_level": 3,  # high, as one score per cited card
        "no_help": 0,
        "listen_slots": 0,
        "early_solution": 0,
    }
    (citation_span,) = [span for span in spans if span.name == "citations"]
    assert citation_span.attributes["langfuse.observation.metadata.cited_ids"] == '["R1"]'
    assert {"user.id", "session.id"} <= set(citation_span.attributes)


def test_a_prompt_attack_sends_the_guardrail_blocked_score(
    traced: TestClient,
    guardrail: FakeGuardrail,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    score_requests: list[dict[str, Any]],
):
    signup(traced)
    part_id = start_part(traced)
    guardrail.block(Source.INPUT)
    send(traced, part_id, REAL_MESSAGE)

    spans = flushed_spans(langfuse_client, exporter)

    scores = scores_for(score_requests, trace_id_of(spans))
    assert scores["guardrail_blocked"] == 1
    assert scores["guardrail_failed"] == 0


def test_a_failed_guardrail_sends_the_guardrail_failed_score(
    traced: TestClient,
    guardrail: FakeGuardrail,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    score_requests: list[dict[str, Any]],
):
    signup(traced)
    part_id = start_part(traced)
    guardrail.fail(TimeoutError("synthetic timeout"))
    send(traced, part_id, REAL_MESSAGE)

    spans = flushed_spans(langfuse_client, exporter)

    scores = scores_for(score_requests, trace_id_of(spans))
    assert scores["guardrail_failed"] == 1
    assert scores["guardrail_blocked"] == 0


def test_one_evidence_score_for_the_weakest_cited_card(
    traced: TestClient,
    knowledge: FakeKnowledge,
    llm: FakeChatModel,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    score_requests: list[dict[str, Any]],
):
    signup(traced)
    part_id = start_part(traced)
    knowledge.research = [
        ResearchHit(
            id=4,
            title="Synthetic high study",
            url=None,
            evidence_level="high",
            chunk_text="Synthetic excerpt.",
            score=0.6,
        ),
        ResearchHit(
            id=5,
            title="Synthetic low study",
            url=None,
            evidence_level="low",
            chunk_text="Synthetic excerpt.",
            score=0.62,
        ),
    ]
    llm.drafts = [{"text": "Two studies help [R1] and [R2].", "cited_ids": ["R1", "R2"]}]
    send(traced, part_id, REAL_MESSAGE)

    spans = flushed_spans(langfuse_client, exporter)

    trace_id = trace_id_of(spans)
    values = [
        item["value"]
        for item in score_requests
        if item["traceId"] == trace_id and item["name"] == "evidence_level"
    ]
    assert values == [1.0]  # one score, for the low card: the weakest of the high and low cards


def test_no_citation_sends_no_evidence_score_at_all(
    traced: TestClient,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    score_requests: list[dict[str, Any]],
):
    signup(traced)
    part_id = start_part(traced)
    send(traced, part_id, REAL_MESSAGE)

    spans = flushed_spans(langfuse_client, exporter)

    scores = scores_for(score_requests, trace_id_of(spans))
    assert "evidence_level" not in scores
    assert not [item for item in score_requests if item["name"] == "evidence_level"]


def test_a_cited_card_with_an_unknown_level_sends_no_evidence_score(
    traced: TestClient,
    knowledge: FakeKnowledge,
    llm: FakeChatModel,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    score_requests: list[dict[str, Any]],
):
    signup(traced)
    part_id = start_part(traced)
    knowledge.research = [
        ResearchHit(
            id=4,
            title="Synthetic study with an old level",
            url=None,
            evidence_level="rct",
            chunk_text="Synthetic excerpt.",
            score=0.5,
        )
    ]
    llm.drafts = [{"text": "A study helps [R1].", "cited_ids": ["R1"]}]
    send(traced, part_id, REAL_MESSAGE)

    spans = flushed_spans(langfuse_client, exporter)

    assert "evidence_level" not in scores_for(score_requests, trace_id_of(spans))


def test_a_classifier_failure_sends_classifier_failed_one(
    traced: TestClient,
    classifier: FakeClassifier,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    score_requests: list[dict[str, Any]],
):
    signup(traced)
    part_id = start_part(traced)
    classifier.fail(TimeoutError("the classifier timed out"))
    send(traced, part_id, REAL_MESSAGE)

    spans = flushed_spans(langfuse_client, exporter)

    scores = scores_for(score_requests, trace_id_of(spans))
    assert scores["classifier_failed"] == 1
    assert "risk_level" not in scores


def test_a_masking_error_drops_the_whole_batch(
    traced: TestClient,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    def broken(text: str) -> str:
        raise RuntimeError("synthetic masking failure")

    signup(traced)
    part_id = start_part(traced)
    send(traced, part_id, REAL_MESSAGE)
    monkeypatch.setattr(tracing, "mask_text", broken)

    with caplog.at_level(logging.WARNING, logger="app.tracing"):
        spans = flushed_spans(langfuse_client, exporter)

    assert spans == []
    assert "Langfuse masking failed (RuntimeError)" in caplog.text


def test_no_langfuse_keys_means_tracing_is_off(
    engine: Engine,
    settings: Settings,
    clock: FakeClock,
    insight: Mock,
    knowledge: FakeKnowledge,
    llm: FakeChatModel,
    classifier: FakeClassifier,
    noa: User,
):
    off = Tracing.from_settings(
        Settings(jwt_secret=TEST_JWT_SECRET, langfuse_public_key="", langfuse_secret_key="")
    )
    app = create_session_app(
        engine=engine,
        settings=settings,
        clock=clock,
        insight=insight,
        knowledge=knowledge,
        llm=llm,
        classifier=classifier,
        embeddings=FakeEmbeddings(),
        tracing=off,
    )

    with TestClient(app) as client:
        client.post("/auth/login", json={"email": NOA_EMAIL, "password": NOA_PASSWORD})
        part_id = start_part(client)
        response = send(client, part_id, REAL_MESSAGE)

    assert not off.enabled
    assert off.start_run(noa, uuid.uuid4()).callbacks == []
    assert response.status_code == 200
    assert len(llm.calls) == 1


def test_a_4000_character_adversarial_text_is_checked_in_under_100_ms():
    text = "a" * 2000 + "@" + "-" * 1999  # no email in it, so nothing is masked

    started = time.perf_counter()
    masked = mask_text(text)
    elapsed = time.perf_counter() - started

    assert masked == text
    assert elapsed < 0.1


def test_two_emails_with_no_space_between_them_are_both_masked():
    assert mask_text("noa@example.comnoa2@example.com") == REDACTED * 2


def test_a_long_email_local_part_is_masked_in_full():
    local_part = "n" * 70  # longer than RFC 5321 allows, but it must not leak a prefix
    assert mask_text(f"{local_part}@example.com") == REDACTED


def test_each_response_sends_one_depth_label_and_one_needs_library_score(
    traced: TestClient,
    classifier: FakeClassifier,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    score_requests: list[dict[str, Any]],
):
    signup(traced)
    part_id = start_part(traced)
    classifier.answer(Level.NONE, Depth.LIGHT, needs_library=False)
    send(traced, part_id, REAL_MESSAGE)

    spans = flushed_spans(langfuse_client, exporter)

    scores = [item for item in score_requests if item["traceId"] == trace_id_of(spans)]
    assert [item["value"] for item in scores if item["name"] == "depth"] == ["light"]
    assert [item["value"] for item in scores if item["name"] == "needs_library"] == [0.0]


def test_a_listening_reply_that_gives_advice_sends_early_solution_one(
    traced: TestClient,
    knowledge: FakeKnowledge,
    llm: FakeChatModel,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    score_requests: list[dict[str, Any]],
):
    signup(traced)
    part_id = start_part(traced)
    knowledge.research = [
        ResearchHit(
            id=4,
            title="Synthetic study four",
            url=None,
            evidence_level="high",
            chunk_text="Synthetic excerpt.",
            score=0.5,
        )
    ]
    llm.drafts = [
        {
            "text": "Early research suggests a walk helps [R1].",
            "cited_ids": ["R1"],
            "gives_advice": True,
        }
    ]
    send(traced, part_id, REAL_MESSAGE)

    spans = flushed_spans(langfuse_client, exporter)

    assert scores_for(score_requests, trace_id_of(spans))["early_solution"] == 1


def test_a_fallback_reply_is_not_advice_and_sends_early_solution_zero(
    traced: TestClient,
    llm: FakeChatModel,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    score_requests: list[dict[str, Any]],
):
    # The break it would catch: advice that the user never sees (the fallback text) counted as an
    # early solution. Advice with no citation fails the check twice, so the fallback is shown.
    signup(traced)
    part_id = start_part(traced)
    llm.drafts = [
        {"text": "Try a short walk.", "gives_advice": True},
        {"text": "Try a long walk.", "gives_advice": True},
    ]
    send(traced, part_id, REAL_MESSAGE)

    spans = flushed_spans(langfuse_client, exporter)

    assert scores_for(score_requests, trace_id_of(spans))["early_solution"] == 0


def test_a_reply_that_solves_sends_no_early_solution_score(
    traced: TestClient,
    classifier: FakeClassifier,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    score_requests: list[dict[str, Any]],
):
    signup(traced)
    part_id = start_part(traced)
    classifier.answer(Level.NONE, reaction=Reaction.WANTS_HELP)
    send(traced, part_id, REAL_MESSAGE)

    spans = flushed_spans(langfuse_client, exporter)

    assert "early_solution" not in scores_for(score_requests, trace_id_of(spans))


def test_no_help_is_sent_for_every_response_even_a_light_one(
    traced: TestClient,
    classifier: FakeClassifier,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    score_requests: list[dict[str, Any]],
):
    signup(traced)
    part_id = start_part(traced)
    classifier.answer(Level.NONE, Depth.LIGHT, needs_library=False, reaction=Reaction.NO_HELP)
    send(traced, part_id, REAL_MESSAGE)

    spans = flushed_spans(langfuse_client, exporter)

    scores = scores_for(score_requests, trace_id_of(spans))
    assert scores["no_help"] == 1
    assert "listen_slots" not in scores  # a light message has no listening to count
    assert "early_solution" not in scores  # and no listening phase to judge


def test_listen_slots_counts_the_slots_heard_so_far_in_a_deep_part(
    traced: TestClient,
    classifier: FakeClassifier,
    langfuse_client: Langfuse,
    exporter: InMemorySpanExporter,
    score_requests: list[dict[str, Any]],
):
    signup(traced)
    part_id = start_part(traced)
    classifier.answer(Level.NONE, slots=[Slot.WHAT])
    send(traced, part_id, REAL_MESSAGE)
    classifier.answer(Level.NONE, slots=[Slot.NEED])
    send(traced, part_id, "Still talking about the diary.")

    flushed_spans(langfuse_client, exporter)  # sends the scores queued by both messages

    assert [item["value"] for item in score_requests if item["name"] == "listen_slots"] == [1, 2]
