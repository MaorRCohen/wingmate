"""Conversation depth: light (a friendly conversation) or deep (a heavier moment: loneliness,
distress, anything emotionally heavy). One persona answers both. Depth only changes how much
therapeutic structure a reply uses.

The classifier reports the depth of each message in the same call as the safety level. The depth
of a part then follows the messages with hysteresis: a deep classification takes effect at once, and
a part goes back to light only after SWITCH_BACK_STREAK light classifications in a row. A failed
classification counts as deep.
"""

from __future__ import annotations

from enum import StrEnum


class Depth(StrEnum):
    LIGHT = "light"
    DEEP = "deep"


# Design default: a clinician reviews it before launch. Consecutive light classifications needed
# before a deep part goes back to light.
SWITCH_BACK_STREAK = 2


def next_depth(previous: Depth | None, streak: int, classified: Depth) -> tuple[Depth, int]:
    """The depth and the light streak after one more classified message of the part.

    previous is None for the first message of a part, which takes what it is classified as.
    """
    if previous is None:
        return classified, 0
    if classified is Depth.DEEP:
        return Depth.DEEP, 0
    if previous is Depth.LIGHT:
        return Depth.LIGHT, 0
    streak += 1
    if streak >= SWITCH_BACK_STREAK:
        return Depth.LIGHT, 0
    return Depth.DEEP, streak
