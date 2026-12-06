"""Conversation modes: friend (small talk, the user's day, thanks) and therapist (loneliness,
distress, relationships, anything emotionally heavy).

The classifier reports the mode of each message in the same call as the safety level. The reply
mode of a part then follows the messages with hysteresis: a therapist classification takes effect
at once, and a part goes back to friend only after SWITCH_BACK_STREAK friend classifications in a
row. A failed classification counts as therapist.
"""

from __future__ import annotations

from enum import StrEnum


class Mode(StrEnum):
    FRIEND = "friend"
    THERAPIST = "therapist"


# Design default: a clinician reviews it before launch. Consecutive friend classifications needed
# before a therapist part goes back to friend.
SWITCH_BACK_STREAK = 2


def next_mode(previous: Mode | None, streak: int, classified: Mode) -> tuple[Mode, int]:
    """The reply mode and the friend streak after one more classified message of the part.

    previous is None for the first message of a part, which takes what it is classified as.
    """
    if previous is None:
        return classified, 0
    if classified is Mode.THERAPIST:
        return Mode.THERAPIST, 0
    if previous is Mode.FRIEND:
        return Mode.FRIEND, 0
    streak += 1
    if streak >= SWITCH_BACK_STREAK:
        return Mode.FRIEND, 0
    return Mode.THERAPIST, streak
