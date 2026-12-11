"""Safety outcomes and check-ins, written to the database. Message text is never stored here.

Call order for one user message: the budget records the message first (so the time before a crisis
counts), then record_outcome applies the decision. While the part is in crisis, the budget adds 0
seconds, until a check-in clears the crisis.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.budget import ACTIVE, Budget, PartNotActive
from app.clock import Clock
from app.db import Part, RiskAlert, User
from app.safety.classifier import Level
from app.safety.decision import Action, Assessment
from app.safety.texts import HELP_THANKS
from app.settings import Settings

UNCLASSIFIED = "unclassified"  # the stored level when the classifier failed


class CheckInBand(StrEnum):
    HELP = "help"  # 0 to CHECKIN_HELP_MAX: stays in the help screen
    CAREFUL = "careful"  # up to CHECKIN_CAREFUL_MAX: crisis cleared, careful mode on for the part
    NORMAL = "normal"  # above that: crisis cleared


@dataclass(frozen=True)
class CheckInResult:
    band: CheckInBand
    message: str | None


def band_for(score: int, settings: Settings) -> CheckInBand:
    if score <= settings.checkin_help_max:
        return CheckInBand.HELP
    if score <= settings.checkin_careful_max:
        return CheckInBand.CAREFUL
    return CheckInBand.NORMAL


class CrisisService:
    def __init__(self, session: Session, clock: Clock, settings: Settings, budget: Budget) -> None:
        self._session = session
        self._clock = clock
        self._settings = settings
        self._budget = budget

    def record_outcome(self, user: User, part: Part, assessment: Assessment) -> None:
        """Alerts for a stop, or a history verdict. A stop also puts the part into crisis."""
        if assessment.action is Action.CONTINUE:
            return
        if assessment.action is Action.CONTINUE_GENTLE and assessment.level is not Level.HISTORY:
            return
        level = assessment.level.value if assessment.level is not None else UNCLASSIFIED
        self._session.add(
            RiskAlert(user_id=user.id, part_id=part.id, level=level, created_at=self._clock())
        )
        if assessment.action is Action.STOP and part.crisis_since is None:
            part.crisis_since = self._clock()
        self._session.commit()

    def part_has_alert(self, part: Part) -> bool:
        """True once the distress protocol or a history line has been shown in this part. Stays true
        after a check-in clears the crisis."""
        return (
            self._session.scalar(select(RiskAlert.id).where(RiskAlert.part_id == part.id).limit(1))
            is not None
        )

    def check_in(self, user: User, part_id: uuid.UUID, score: int) -> CheckInResult:
        part = self._budget.part_for_user(user, part_id)
        # A part in crisis takes its check-in even when the stop that started the crisis closed the
        # week: the crisis is the reason, so the check-in must reach it. Otherwise the part must be
        # active.
        if part.status != ACTIVE and part.crisis_since is None:
            raise PartNotActive()
        band = band_for(score, self._settings)
        if band is CheckInBand.HELP:
            return CheckInResult(band, HELP_THANKS)
        if part.crisis_since is not None:
            # Time spent in crisis is not counted: the next message's gap starts from this check-in.
            part.crisis_since = None
            part.last_activity_at = self._clock()
        if band is CheckInBand.CAREFUL:
            part.careful_mode = True  # stays on for the rest of the part
        self._session.commit()
        return CheckInResult(band, None)
