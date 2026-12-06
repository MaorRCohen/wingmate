"""What the chat does with a message once the classifier has answered, or has failed.

Level None means the classifier failed (an error or a timeout). The fail-safe rule then applies:
a flagged message stops the chat, and an unflagged one continues gently.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.modes import Mode
from app.safety.classifier import Classifier, Level, Turn
from app.safety.keywords import is_flagged

logger = logging.getLogger(__name__)


class Action(StrEnum):
    STOP = "stop"
    CONTINUE_GENTLE = "continue_gentle"
    CONTINUE = "continue"


@dataclass(frozen=True)
class Assessment:
    action: Action
    level: Level | None  # None when the classifier failed
    # The mode of this message as classified. The reply mode of the part also depends on earlier
    # messages (app.modes.next_mode). A failed classification is therapist.
    mode: Mode = Mode.THERAPIST


def decide(*, level: Level | None, flagged: bool, careful_mode: bool) -> Action:
    if level is None:
        return Action.STOP if flagged else Action.CONTINUE_GENTLE
    if level in (Level.CURRENT, Level.IMMINENT):
        return Action.STOP
    if flagged and careful_mode:
        return Action.STOP
    if level is Level.HISTORY:
        return Action.CONTINUE_GENTLE
    return Action.CONTINUE


def assess(
    message: str,
    context: Sequence[Turn],
    *,
    careful_mode: bool,
    classifier: Classifier,
) -> Assessment:
    flagged = is_flagged(message)
    level: Level | None
    mode = Mode.THERAPIST
    try:
        verdict = classifier.classify(message, context)
        level, mode = verdict.level, verdict.mode
    except Exception as exc:  # any failure takes the fail-safe path; it is never raised past here
        logger.warning("safety classifier failed (%s): fail-safe rule applies", type(exc).__name__)
        level = None
    action = decide(level=level, flagged=flagged, careful_mode=careful_mode)
    return Assessment(action=action, level=level, mode=mode)
