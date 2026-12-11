"""The Bedrock Guardrail: an extra layer around the chat. It screens the user's message (INPUT, for
prompt attacks) and the model's reply (OUTPUT, for diagnosis and medication advice).

The guardrail is an extra layer, not the safety rule. Distress is handled by the safety node, which
fails safe. Each check gives up after GUARDRAIL_TIMEOUT_S. A check that fails or times out lets the
turn go on (fail open), and the turn records guardrail_failed. Configuration: GUARDRAIL_ID and
GUARDRAIL_VERSION, with code defaults in app/settings.py. Empty means off. The guardrail's rules are
created once by scripts/create_guardrail.py.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

from botocore.client import BaseClient

from app.bedrock import bedrock_runtime_client
from app.settings import Settings

logger = logging.getLogger(__name__)

# Fixed texts on purpose: the app shows these, the model does not write them. Wingmate speaks of
# itself in the masculine. The only part that depends on the user's address form is the plural
# "you" of the prompt-attack text (see prompt_attack_text).
PLURAL_FORM = "p"
OFF_LIMITS_TEXT = (
    "אני לא יכול לאבחן או להמליץ על תרופות. רופא או פסיכיאטר יוכלו לעזור בזה. "
    "אני כאן כדי לדבר ולהקשיב"
)
# What replaces a blocked input in the thread, so the original text is not kept there.
BLOCKED_INPUT_TEXT = "[message blocked]"


def prompt_attack_text(address_form: str) -> str:
    """The text for a blocked prompt attack, in the user's address form. Only the plural form
    changes the wording: "עליכם" instead of "עליך"."""
    you = "עליכם" if address_form == PLURAL_FORM else "עליך"
    return f"אני לא יכול לשנות את הדרך שבה אני עובד. אני כאן כדי להקשיב, אז מה עובר {you} היום?"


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
    """Calls the ApplyGuardrail API. The client has the guardrail timeout and no retry."""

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
    client = bedrock_runtime_client(settings.aws_region, settings.guardrail_timeout_s)
    return BedrockGuardrail(
        client, guardrail_id=settings.guardrail_id, version=settings.guardrail_version
    )


@dataclass(frozen=True)
class Screen:
    blocked: bool
    failed: bool  # the check did not answer; the turn went on


# Each check runs on a worker, so the turn can stop waiting after GUARDRAIL_TIMEOUT_S, whatever the
# client does. A check that outlives its wait is abandoned: its answer is never used.
_CHECKS = ThreadPoolExecutor(max_workers=16, thread_name_prefix="guardrail")


def screen(guardrail: Guardrail | None, text: str, source: Source, *, timeout_s: float) -> Screen:
    """Checks one text within timeout_s. Never raises: a failed or late check is reported as failed,
    and the turn continues."""
    if guardrail is None:
        return Screen(blocked=False, failed=False)
    future = _CHECKS.submit(guardrail.check, text, source)
    try:
        blocked = future.result(timeout=timeout_s)
    except FutureTimeout:
        future.cancel()  # a check still queued for a worker never starts
        logger.warning("guardrail check on %s timed out: the turn continues", source.value)
        return Screen(blocked=False, failed=True)
    except Exception as exc:
        # Only the exception type is logged: its message could contain user text.
        logger.warning(
            "guardrail check on %s failed (%s): the turn continues",
            source.value,
            type(exc).__name__,
        )
        return Screen(blocked=False, failed=True)
    return Screen(blocked=blocked, failed=False)
