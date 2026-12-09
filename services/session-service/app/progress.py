"""When a progress email may be asked for, and what it is measured from.

A talk week is a week of the user's in which a message was sent (a part with last_activity_at, at
or before the moment counted). The first progress email needs TALK_WEEKS_PER_EMAIL talk weeks. Each
later one needs TALK_WEEKS_PER_EMAIL more than the talk weeks counted when the last one was asked
for (user.progress_email_consent_at). The count at that moment is recomputed from the rows, so no
number is stored, and it can only go up.

Only the weeks count; the content of the email is insight-service's (app.progress_email there).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.db import Part, User, Week

TALK_WEEKS_PER_EMAIL = 4


@dataclass(frozen=True)
class ProgressStatus:
    eligible: bool
    weeks_with_talks: int  # the talk weeks up to now
    weeks_needed: int  # talk weeks still to go before the next email (0 when eligible)


def talk_weeks_until(session: Session, user_id: uuid.UUID, until: datetime) -> int:
    """The number of weeks of the user's in which a message was sent at or before `until`."""
    count = session.scalar(
        select(func.count(distinct(Week.id)))
        .select_from(Part)
        .join(Week, Week.id == Part.week_id)
        .where(
            Week.user_id == user_id,
            Part.last_activity_at.is_not(None),
            Part.last_activity_at <= until,
        )
    )
    return count or 0


def progress_status(weeks_now: int, weeks_at_last_email: int | None) -> ProgressStatus:
    """The rule, on two counts: the talk weeks now, and the count when the last email was asked for
    (None when none was). Pure: no database."""
    if weeks_at_last_email is None:
        needed_total = TALK_WEEKS_PER_EMAIL
    else:
        needed_total = weeks_at_last_email + TALK_WEEKS_PER_EMAIL
    remaining = max(0, needed_total - weeks_now)
    return ProgressStatus(
        eligible=remaining == 0,
        weeks_with_talks=weeks_now,
        weeks_needed=remaining,
    )


def status_for(session: Session, user: User, now: datetime) -> ProgressStatus:
    weeks_now = talk_weeks_until(session, user.id, now)
    asked = user.progress_email_consent_at
    weeks_then = None if asked is None else talk_weeks_until(session, user.id, asked)
    return progress_status(weeks_now, weeks_then)
