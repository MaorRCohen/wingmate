"""Listen first: what the persona has heard of a deep part, and when it may ask or solve.

A deep part starts by listening. Three slots are heard: what happened (WHAT), how the user feels
(FEEL) and what they need (NEED). Once all three are filled and the part is a few messages old, the
persona may ask. If a slot is still missing after several messages, it focuses on that one. Only
when the user asks for help does the part move to solving.

Pure functions, no database, no Bedrock. The classifier reports the slots and the reaction of each
message. The rules here apply only while the depth of the part is deep. The caller resets the state
on a new part. "I don't know" about a slot counts as filled, because the classifier reports it so.
A failed classification is passed as no slots and Reaction.NONE, so nothing is erased.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class Slot(StrEnum):
    WHAT = "what"
    FEEL = "feel"
    NEED = "need"


SLOT_ORDER = (Slot.WHAT, Slot.FEEL, Slot.NEED)


class Reaction(StrEnum):
    NONE = "none"
    WANTS_HELP = "wants_help"
    NO_HELP = "no_help"


class Phase(StrEnum):
    LISTEN = "listen"
    FOCUS = "focus"
    ASK = "ask"
    SOLVE = "solve"


# The phases in which the persona is still listening: research uses only understanding cards.
LISTENING_PHASES = frozenset({Phase.LISTEN, Phase.FOCUS, Phase.ASK})


# Design defaults: a clinician reviews them before launch. Messages needed before the persona may
# ask, and the message count from which a still-missing slot is focused on.
MIN_MESSAGES = 2
FOCUS_AFTER = 4


@dataclass(frozen=True)
class Listening:
    slots: frozenset[Slot]
    messages: int
    solving: bool


def next_listening(
    previous: Listening | None, slots: Iterable[Slot], reaction: Reaction
) -> Listening:
    """The state after one more deep message of the part.

    previous is None for the first deep message of a part, which starts with nothing heard.
    """
    heard = previous.slots if previous is not None else frozenset()
    count = previous.messages if previous is not None else 0
    solving = previous.solving if previous is not None else False
    return Listening(
        slots=heard | frozenset(slots),
        messages=count + 1,
        solving=solving or reaction is Reaction.WANTS_HELP,
    )


def missing(state: Listening) -> list[Slot]:
    """The slots not heard yet, in SLOT_ORDER."""
    return [slot for slot in SLOT_ORDER if slot not in state.slots]


def phase(state: Listening) -> Phase:
    if state.solving:
        return Phase.SOLVE
    if not missing(state) and state.messages >= MIN_MESSAGES:
        return Phase.ASK
    if state.messages >= FOCUS_AFTER and missing(state):
        return Phase.FOCUS
    return Phase.LISTEN
