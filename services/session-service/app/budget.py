"""The weekly 50-minute budget: week windows, parts, and how time is counted.

A user's week starts at 00:00 in WEEK_TIMEZONE on the weekday they signed up and lasts 7 days.
Time is counted per user message: the gap since the previous message, capped at IDLE_CAP_MINUTES.
The first message of a part adds nothing. Routes turn the exceptions below into HTTP answers.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clock import Clock
from app.db import Part, User, Week
from app.insight_client import InsightClient
from app.settings import Settings

logger = logging.getLogger(__name__)

WEEK_BUDGET_MINUTES = 50
WEEK_BUDGET_SECONDS = WEEK_BUDGET_MINUTES * 60
WEEK_LENGTH = timedelta(days=7)
ACTIVE = "active"
PAUSED = "paused"
CLOSED = "closed"


class WeekExhausted(Exception):
    """The week's budget is used up. next_reset_at is when the next week starts."""

    def __init__(self, next_reset_at: datetime) -> None:
        super().__init__("the week's budget is used up")
        self.next_reset_at = next_reset_at


class PartNotFound(Exception):
    """No part with that id belongs to this user."""


class PartNotActive(Exception):
    """The part is closed (its week used up its budget), so it takes no messages or pause."""


class PartInCrisis(Exception):
    """The part is in crisis. Only a check-in clears a crisis, so the part takes no message or pause
    until then."""


@dataclass(frozen=True)
class WeekWindow:
    starts_on: date
    next_reset_at: datetime


@dataclass(frozen=True)
class BudgetStatus:
    minutes_left: int  # rounded down
    next_reset_at: datetime
    in_crisis: bool  # the week's latest part is in crisis, until a check-in clears it
    crisis_part_id: uuid.UUID | None  # that part, when in_crisis: the check-in goes to it
    active_part: Part | None
    week_closed: bool


def minutes_left_of(seconds_used: int) -> int:
    """The one rule for minutes left, used by every answer that shows them: the seconds left in the
    week's budget, rounded down to whole minutes, never below zero. Rounding down means the user is
    never promised time that is not there."""
    return max(0, WEEK_BUDGET_SECONDS - seconds_used) // 60


def minutes_used_of(seconds_used: int) -> int:
    """The minutes used, always as the budget less the minutes left (so it is rounded up, and the
    two numbers add up to the budget on every screen)."""
    return WEEK_BUDGET_MINUTES - minutes_left_of(seconds_used)


def reset_moment(day: date, zone: ZoneInfo) -> datetime:
    """00:00 on `day` in the zone: the moment a week starts."""
    return datetime.combine(day, time.min, tzinfo=zone)


def reset_weekday(signed_up_at: datetime, zone: ZoneInfo) -> int:
    """The weekday a user's weeks reset on: the signup weekday in the zone (Monday is 0)."""
    return signed_up_at.astimezone(zone).weekday()


def week_window(signed_up_at: datetime, now: datetime, zone: ZoneInfo) -> WeekWindow:
    """The week that contains `now`. Its reset day is the weekday of signup, read in the zone."""
    day_of_reset = reset_weekday(signed_up_at, zone)
    local_now = now.astimezone(zone)
    days_since_reset = (local_now.weekday() - day_of_reset) % 7
    starts_on = local_now.date() - timedelta(days=days_since_reset)
    return WeekWindow(
        starts_on=starts_on,
        next_reset_at=reset_moment(starts_on + WEEK_LENGTH, zone),
    )


class Budget:
    """Counts the weekly budget. Every method works on the user's current week."""

    def __init__(
        self, session: Session, clock: Clock, settings: Settings, insight: InsightClient
    ) -> None:
        self._session = session
        self._clock = clock
        self._zone = ZoneInfo(settings.week_timezone)
        self._idle_cap_seconds = settings.idle_cap_minutes * 60
        self._insight = insight

    def status(self, user: User) -> BudgetStatus:
        week = self._current_week(user)
        active = self._active_part(week)
        # The week's latest part, even when a stop that used up the week has closed it: the crisis
        # stays until a check-in clears it, and the check-in must still reach its part.
        latest = self._latest_part(week)
        in_crisis = latest is not None and latest.crisis_since is not None
        return BudgetStatus(
            minutes_left=minutes_left_of(week.seconds_used),
            next_reset_at=self._next_reset_at(week),
            in_crisis=in_crisis,
            crisis_part_id=latest.id if in_crisis else None,
            active_part=active,
            week_closed=week.closed_at is not None,
        )

    def start_or_get_part(self, user: User) -> tuple[Part, bool]:
        """Returns the week's active part (created=False), or starts a new one (created=True)."""
        week = self._current_week(user)
        if week.closed_at is not None:
            raise WeekExhausted(self._next_reset_at(week))
        active = self._active_part(week)
        if active is not None:
            return active, False
        part = Part(
            week_id=week.id,
            langgraph_thread_id=self._week_thread_id(week),
            started_at=self._clock(),
            seconds=0,
            status=ACTIVE,
        )
        self._session.add(part)
        self._session.commit()
        return part, True

    def reset_weekday_for(self, user: User) -> int:
        """The weekday the user's weeks reset on (datetime.weekday() numbering)."""
        return reset_weekday(user.created_at, self._zone)

    def record_message(self, part: Part, at: datetime | None = None) -> bool:
        """Counts the time since the last message. True when this message closes the week.

        `at` is when the message arrived. The chat records it after the reply, so it passes that
        time in; the gap is counted to the arrival, not to the moment of the write.
        """
        if part.status != ACTIVE:
            raise PartNotActive()
        week = self._session.get(Week, part.week_id)
        now = at if at is not None else self._clock()
        added = self._added_seconds(part, week, now)
        part.seconds += added
        week.seconds_used += added
        part.last_activity_at = now
        closes_week = week.seconds_used >= WEEK_BUDGET_SECONDS
        if closes_week:
            week.closed_at = now
            part.status = CLOSED
            part.ended_at = now
        self._session.commit()
        return closes_week

    def minutes_left_after(self, part: Part, at: datetime) -> int:
        """The minutes left once a message arriving at `at` is counted. Nothing is written."""
        week = self._session.get(Week, part.week_id)
        added = self._added_seconds(part, week, at)
        return minutes_left_of(week.seconds_used + added)

    def claim_time_notice(self, part: Part) -> bool:
        """True the first time this is asked in the week, and records that the notice is shown.
        False after that."""
        week = self._session.get(Week, part.week_id)
        if week.time_notice_shown:
            return False
        week.time_notice_shown = True
        self._session.commit()
        return True

    def _added_seconds(self, part: Part, week: Week, now: datetime) -> int:
        """The seconds a message arriving at `now` adds: the gap since the part's previous message,
        capped at the idle cap and at what the budget has left. The first message of a part adds
        nothing, and so does any message while the part is in crisis."""
        if part.last_activity_at is None or part.crisis_since is not None:
            return 0
        elapsed = int((now - part.last_activity_at).total_seconds())
        gap = max(0, min(elapsed, self._idle_cap_seconds))
        return min(gap, WEEK_BUDGET_SECONDS - week.seconds_used)  # never past the budget

    def part_for_user(self, user: User, part_id: uuid.UUID) -> Part:
        part = self._session.scalar(
            select(Part)
            .join(Week, Part.week_id == Week.id)
            .where(Part.id == part_id, Week.user_id == user.id)
        )
        if part is None:
            raise PartNotFound()
        return part

    def pause(self, user: User, part_id: uuid.UUID) -> Part:
        part = self.part_for_user(user, part_id)
        if part.crisis_since is not None:
            raise PartInCrisis()  # only a check-in clears the crisis, so no pause before it
        if part.status == PAUSED:
            return part  # already paused: nothing new to save or tell insight
        if part.status != ACTIVE:
            raise PartNotActive()
        part.status = PAUSED
        part.ended_at = self._clock()
        self._session.commit()
        try:
            self._insight.part_paused(user_id=user.id, part_id=part.id, week_id=part.week_id)
        except Exception:
            # The pause is already saved. insight-service picks up unsent events later.
            logger.exception("insight-service was not told that part %s was paused", part.id)
        return part

    def _current_week(self, user: User) -> Week:
        window = week_window(user.created_at, self._clock(), self._zone)
        week = self._week_starting(user, window.starts_on)
        if week is None:
            week = Week(user_id=user.id, starts_on=window.starts_on, seconds_used=0)
            self._session.add(week)
            try:
                self._session.commit()
            except IntegrityError:
                # A concurrent request created this week first; use that row.
                self._session.rollback()
                week = self._week_starting(user, window.starts_on)
        return week

    def _week_starting(self, user: User, starts_on: date) -> Week | None:
        return self._session.scalar(
            select(Week).where(Week.user_id == user.id, Week.starts_on == starts_on)
        )

    def _week_thread_id(self, week: Week) -> str:
        """Shared by all parts of the week. A week with no parts yet gets a new id."""
        shared = self._session.scalar(
            select(Part.langgraph_thread_id).where(Part.week_id == week.id).limit(1)
        )
        return shared or str(uuid.uuid4())

    def _active_part(self, week: Week) -> Part | None:
        return self._session.scalar(
            select(Part).where(Part.week_id == week.id, Part.status == ACTIVE)
        )

    def _latest_part(self, week: Week) -> Part | None:
        return self._session.scalar(
            select(Part).where(Part.week_id == week.id).order_by(Part.started_at.desc()).limit(1)
        )

    def _next_reset_at(self, week: Week) -> datetime:
        return reset_moment(week.starts_on + WEEK_LENGTH, self._zone)
