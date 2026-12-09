"""The journey page's weeks: the user's weeks, each with what insight-service holds for it.

The weeks and their minutes come from the database (as /history/weeks). The feelings, topics and
task come from insight-service. When insight-service cannot be reached, or answers something that is
not the journey, the weeks are still listed, with feelings, topics and task set to null: the page
shows the weeks without their details. It never fails because of insight-service.
"""

from __future__ import annotations

import logging
import uuid

from wingmate_common.feelings import feeling

from app.history import WeekSummary
from app.insight_client import InsightClient, InsightJourney, InsightUnavailable, InsightWeek
from app.schemas import JourneyFeelingOut, JourneyTaskOut, JourneyWeekOut

logger = logging.getLogger(__name__)


def journey_for(
    weeks: list[WeekSummary],
    insight: InsightClient,
    user_id: uuid.UUID,
    *,
    timeout_s: float,
) -> list[JourneyWeekOut]:
    """The weeks with their details. Insight-service's failure leaves the details out (null)."""
    try:
        details: InsightJourney | None = insight.journey(user_id, timeout_s=timeout_s)
    except InsightUnavailable as exc:
        logger.warning("journey: insight-service unavailable (%s)", exc)
        details = None
    return journey_weeks(weeks, details)


def journey_weeks(weeks: list[WeekSummary], details: InsightJourney | None) -> list[JourneyWeekOut]:
    """Pure merge: None details means insight-service did not answer."""
    if details is None:
        return [_week_out(week, feelings=None, topics=None, task=None) for week in weeks]
    by_week = {item.week_id: item for item in details.weeks}
    out: list[JourneyWeekOut] = []
    for week in weeks:
        item = by_week.get(week.week_id)
        if item is None:  # insight-service has nothing for this week (yet)
            out.append(_week_out(week, feelings=[], topics=[], task=None))
        else:
            out.append(_week_out_from(week, item))
    return out


def _week_out_from(week: WeekSummary, item: InsightWeek) -> JourneyWeekOut:
    task = (
        None if item.task is None else JourneyTaskOut(text=item.task.text, status=item.task.status)
    )
    return _week_out(week, feelings=_feelings(item.feelings), topics=list(item.topics), task=task)


def _week_out(
    week: WeekSummary,
    *,
    feelings: list[JourneyFeelingOut] | None,
    topics: list[str] | None,
    task: JourneyTaskOut | None,
) -> JourneyWeekOut:
    return JourneyWeekOut(
        week_id=week.week_id,
        starts_on=week.starts_on,
        minutes_used=week.minutes_used,
        parts=week.parts,
        feelings=feelings,
        topics=topics,
        task=task,
    )


def _feelings(feeling_ids: list[str]) -> list[JourneyFeelingOut]:
    """The id, Hebrew label and group of each feeling. An id outside the closed list has no label to
    show, so it is left out (insight-service only writes ids from the closed list)."""
    out: list[JourneyFeelingOut] = []
    for feeling_id in feeling_ids:
        try:
            item = feeling(feeling_id)
        except ValueError:
            continue
        out.append(JourneyFeelingOut(id=item.id, label=item.label, group=item.group.value))
    return out
