"""The Bedrock guardrail: off without an id, one ApplyGuardrail call per check, fail-open on errors.

Bedrock is never called: the client is a Mock, and the fake guardrail is in fakes.py.
"""

import threading
import time
from unittest.mock import Mock

import pytest

from app.guardrail import (
    BedrockGuardrail,
    GuardrailError,
    Screen,
    Source,
    build_guardrail,
    screen,
)
from app.settings import Settings
from fakes import FakeGuardrail


@pytest.fixture(autouse=True)
def no_guardrail_environment(monkeypatch):
    monkeypatch.delenv("GUARDRAIL_ID", raising=False)
    monkeypatch.delenv("GUARDRAIL_VERSION", raising=False)


def test_the_guardrail_is_off_when_both_ids_are_empty():
    assert build_guardrail(Settings(guardrail_id="", guardrail_version="")) is None


def test_the_shared_test_settings_keep_the_guardrail_off(settings):
    # The real guardrail is created in AWS and is the default, so the tests override it to empty.
    assert settings.guardrail_id == ""
    assert settings.guardrail_version == ""
    assert build_guardrail(settings) is None


def test_an_id_without_a_version_refuses_to_start():
    with pytest.raises(ValueError, match="GUARDRAIL_ID and GUARDRAIL_VERSION"):
        build_guardrail(Settings(guardrail_id="synthetic-id", guardrail_version=""))


def test_a_version_without_an_id_refuses_to_start():
    with pytest.raises(ValueError, match="GUARDRAIL_ID and GUARDRAIL_VERSION"):
        build_guardrail(Settings(guardrail_id="", guardrail_version="3"))


def test_the_guardrail_timeout_is_three_seconds_by_default():
    assert Settings().guardrail_timeout_s == 3.0


def test_the_guardrail_client_gives_up_at_the_guardrail_timeout_not_the_llm_timeout():
    guardrail = build_guardrail(
        Settings(
            guardrail_id="synthetic-id",
            guardrail_version="3",
            guardrail_timeout_s=2.5,
            llm_timeout_s=7.5,
        )
    )

    assert isinstance(guardrail, BedrockGuardrail)
    assert guardrail.client.meta.config.read_timeout == 2.5
    assert guardrail.client.meta.config.connect_timeout == 2.5


def test_a_check_is_one_apply_guardrail_call_for_its_source():
    client = Mock()
    client.apply_guardrail.return_value = {"action": "NONE"}
    guardrail = BedrockGuardrail(client, guardrail_id="synthetic-id", version="3")

    blocked = guardrail.check("Synthetic message.", Source.INPUT)

    assert blocked is False
    client.apply_guardrail.assert_called_once_with(
        guardrailIdentifier="synthetic-id",
        guardrailVersion="3",
        source="INPUT",
        content=[{"text": {"text": "Synthetic message."}}],
    )


def test_an_intervention_is_a_block():
    client = Mock()
    client.apply_guardrail.return_value = {"action": "GUARDRAIL_INTERVENED"}
    guardrail = BedrockGuardrail(client, guardrail_id="synthetic-id", version="3")

    assert guardrail.check("Synthetic reply.", Source.OUTPUT) is True


def test_an_answer_that_is_neither_none_nor_intervened_is_an_error():
    client = Mock()
    client.apply_guardrail.return_value = {"action": "SOMETHING_ELSE"}
    guardrail = BedrockGuardrail(client, guardrail_id="synthetic-id", version="3")

    with pytest.raises(GuardrailError):
        guardrail.check("Synthetic message.", Source.INPUT)


def test_screening_without_a_guardrail_neither_blocks_nor_fails():
    result = screen(None, "Synthetic message.", Source.INPUT, timeout_s=1.0)

    assert result == Screen(blocked=False, failed=False)


def test_screening_reports_a_block_without_a_failure():
    fake = FakeGuardrail()
    fake.block(Source.OUTPUT)

    result = screen(fake, "Synthetic reply.", Source.OUTPUT, timeout_s=1.0)

    assert result == Screen(blocked=True, failed=False)


def test_a_failed_check_is_reported_as_failed_and_never_as_a_block():
    fake = FakeGuardrail()
    fake.fail(TimeoutError("synthetic timeout"))

    result = screen(fake, "Synthetic message.", Source.INPUT, timeout_s=1.0)

    assert result == Screen(blocked=False, failed=True)


def test_a_check_slower_than_the_timeout_fails_open_and_its_late_answer_is_ignored():
    fake = FakeGuardrail()
    fake.block(Source.INPUT)  # the late answer would be a block, and it must not count
    gate = threading.Event()
    fake.hold(gate)
    try:
        started = time.monotonic()
        result = screen(fake, "Synthetic message.", Source.INPUT, timeout_s=0.1)
        elapsed = time.monotonic() - started
    finally:
        gate.set()

    assert result == Screen(blocked=False, failed=True)
    assert elapsed < 2.0  # the wait ends at the timeout, not when the check would have answered
