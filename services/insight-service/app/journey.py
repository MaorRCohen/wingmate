"""The journey: what insight-service holds for each week, and the delete of one week's rows.

Per week:
- feelings: the week's summary when the week has one (written when it closes). Until then, the
  feelings of its part summaries, in the order they first appear.
- topics: one per part summary, oldest first.
- task: the week's task, or None when the talk agreed none.

Weeks come only from the user's own rows. A user who is being deleted has no journey (empty).
"""

from __future__ import annotations

import uuid
from collections import defaultdict

from sqlalchemy import delete, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db import PartSummary, WeekSummary, WeekTask
from app.schemas import JourneyTaskOut, JourneyWeekOut
from app.tombstone import lock_user, user_is_deleted


def journey_for_user(engine: Engine, user_id: uuid.UUID) -> list[JourneyWeekOut]:
    """One entry per week that has any row for the user. Empty for a user who is being deleted."""
    if user_is_deleted(engine, user_id):
        return []
    with Session(engine) as session:
        parts = session.scalars(
            select(PartSummary)
            .where(PartSummary.user_id == user_id)
            .order_by(PartSummary.created_at, PartSummary.id)
        ).all()
        summaries = {
            row.week_id: row
            for row in session.scalars(select(WeekSummary).where(WeekSummary.user_id == user_id))
        }
        tasks = {
            row.week_id: row
            for row in session.scalars(select(WeekTask).where(WeekTask.user_id == user_id))
        }
    parts_by_week: dict[uuid.UUID, list[PartSummary]] = defaultdict(list)
    for part in parts:  # already oldest first
        parts_by_week[part.week_id].append(part)
    week_ids = sorted(set(parts_by_week) | set(summaries) | set(tasks))
    return [
        JourneyWeekOut(
            week_id=week_id,
            feelings=_feelings_of(summaries.get(week_id), parts_by_week[week_id]),
            topics=[part.topics for part in parts_by_week[week_id] if part.topics.strip()],
            task=_task_of(tasks.get(week_id)),
        )
        for week_id in week_ids
    ]


def forget_week(engine: Engine, user_id: uuid.UUID, week_id: uuid.UUID) -> None:
    """Removes one week's part summaries, week summary and task. Unknown weeks change nothing."""
    with Session(engine) as session:
        lock_user(session, user_id)  # the same lock as every write for the user
        for table in (PartSummary, WeekSummary, WeekTask):
            session.execute(delete(table).where(table.user_id == user_id, table.week_id == week_id))
        session.commit()


def _feelings_of(summary: WeekSummary | None, parts: list[PartSummary]) -> list[str]:
    if summary is not None:
        return list(summary.feelings)
    # No week summary yet: the parts' feelings, each once, in the order they first appear.
    return list(dict.fromkeys(feeling for part in parts for feeling in part.feelings))


def _task_of(task: WeekTask | None) -> JourneyTaskOut | None:
    if task is None:
        return None
    return JourneyTaskOut(text=task.text, status=task.status)
