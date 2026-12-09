"""Request and response bodies of insight-service's /internal API. Synthetic data only."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel


class PartPausedIn(BaseModel):
    """session-service's pause notice, exactly as its insight client sends it."""

    user_id: uuid.UUID
    part_id: uuid.UUID
    week_id: uuid.UUID


class WeekClosedIn(BaseModel):
    """session-service's week-close notice, exactly as its insight client sends it."""

    user_id: uuid.UUID
    week_id: uuid.UUID


class LatestPartOut(BaseModel):
    topics: str
    feelings: list[str]


class OpenTaskOut(BaseModel):
    week_id: uuid.UUID
    text: str


class LatestOut(BaseModel):
    """What the next talk may start from: the last part's topics and feelings, and the open task.
    Each is null when there is none."""

    part: LatestPartOut | None
    task: OpenTaskOut | None


class CardPrefsOut(BaseModel):
    """The user's own card preferences: the cards that helped them and the ones that did not,
    from all their part summaries (the latest summary decides). Empty for a deleted user."""

    helped: list[int]
    not_helped: list[int]


class TaskReportIn(BaseModel):
    """How the week's task went, as the user said it. user_report is the user's own words."""

    status: Literal["done", "skipped"]
    user_report: str | None = None


class JourneyTaskOut(BaseModel):
    text: str
    status: Literal["open", "done", "skipped"]


class JourneyWeekOut(BaseModel):
    """One week of the journey. feelings are feeling ids (wingmate_common.feelings), topics are
    the parts' topics oldest first, and task is None when the week agreed none."""

    week_id: uuid.UUID
    feelings: list[str]
    topics: list[str]
    task: JourneyTaskOut | None


class JourneyOut(BaseModel):
    weeks: list[JourneyWeekOut]
