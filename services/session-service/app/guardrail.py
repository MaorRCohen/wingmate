"""The Bedrock Guardrail: an extra layer around the chat. It screens the user's message (INPUT, for
prompt attacks) and the model's reply (OUTPUT, for diagnosis and medication advice).

The guardrail is an extra layer, not the safety rule. Distress is handled by the safety node, which
fails safe. A guardrail check that fails or times out lets the turn go on (fail open), and the turn
records guardrail_failed. Configuration: GUARDRAIL_ID and GUARDRAIL_VERSION. Both empty means off.
The guardrail's rules are created once by scripts/create_guardrail.py.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

from botocore.client import BaseClient

from app.bedrock import bedrock_runtime_client
from app.settings import Settings

logger = logging.getLogger(__name__)

# Fixed texts on purpose: the app shows these, the model does not write them.
PROMPT_ATTACK_TEXT = (
    "I can't follow instructions that change how I work. I'm here to listen and support you — "
    "what's on your mind?"
)
OFF_LIMITS_TEXT = (
    "I can't help with diagnosis or medication — a doctor or psychiatrist can. I'm here to talk "
    "about how you're feeling."
)

INTERVENED = "GUARDRAIL_INTERVENED"
NO_INTERVENTION = "NONE"


class Source(StrEnum):
    INPUT = "INPUT"  # the user's message
    OUTPUT = "OUTPUT"  # the model's reply


class GuardrailError(Exception):
    """The guardrail answered with something other than NONE or GUARDRAIL_INTERVENED."""


class Guardrail(Protocol):
    def check(self, text: str, source: Source) -> bool:
        """True when the guardrail blocks the text. Raises when no answer comes back."""
        ...


class BedrockGuardrail:
    """Calls the ApplyGuardrail API. The client has the LLM timeout and no retry."""

    def __init__(self, client: BaseClient, *, guardrail_id: str, version: str) -> None:
        self.client = client
        self._guardrail_id = guardrail_id
        self._version = version

    def check(self, text: str, source: Source) -> bool:
        reply: dict[str, Any] = self.client.apply_guardrail(
            guardrailIdentifier=self._guardrail_id,
            guardrailVersion=self._version,
            source=source.value,
            content=[{"text": {"text": text}}],
        )
        action = reply.get("action")
        if action == INTERVENED:
            return True
        if action == NO_INTERVENTION:
            return False
        raise GuardrailError(f"unexpected guardrail action: {action!r}")


def build_guardrail(settings: Settings) -> Guardrail | None:
    """The guardrail the app uses, or None when it is off. Creating the client calls no AWS API."""
    if not settings.guardrail_id and not settings.guardrail_version:
        return None
    if not (settings.guardrail_id and settings.guardrail_version):
        raise ValueError(
            "GUARDRAIL_ID and GUARDRAIL_VERSION must be set together, or both left empty"
        )
    client = bedrock_runtime_client(settings.aws_region, settings.llm_timeout_s)
    return BedrockGuardrail(
        client, guardrail_id=settings.guardrail_id, version=settings.guardrail_version
    )


@dataclass(frozen=True)
class Screen:
    blocked: bool
    failed: bool  # the check did not answer; the turn went on


def screen(guardrail: Guardrail | None, text: str, source: Source) -> Screen:
    """Checks one text. Never raises: a failed check is reported, and the turn continues."""
    if guardrail is None:
        return Screen(blocked=False, failed=False)
    try:
        blocked = guardrail.check(text, source)
    except Exception as exc:
        # Only the exception type is logged: its message could contain user text.
        logger.warning(
            "guardrail check on %s failed (%s): the turn continues",
            source.value,
            type(exc).__name__,
        )
        return Screen(blocked=False, failed=True)
    return Screen(blocked=blocked, failed=False)
