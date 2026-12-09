"""insight-service's /internal API: routes only other Wingmate services call.

Every route needs the shared token. wingmate_common checks it once for the whole router.
- The pause notice and the week-close notice from session-service: answered 202 at once, and the
  work runs after the answer.
- The latest context for the next talk, and the report of the week's task.
- The delete removes the user's rows and writes a tombstone (app.tombstone). It answers 204 for a
  user it has never seen, so account delete can call every service the same way.
- The journey for the journey page, and the delete of one week (app.journey), which the history
  delete calls before it removes the week's conversation.
- The progress email: session-service asks for it after its eligibility check (app.progress_email).
  Answered 202 at once; the email is built and sent after the answer.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from fastapi import BackgroundTasks, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from wingmate_common import create_internal_router

from app.db import PartSummary, WeekTask
from app.journey import forget_week, journey_for_user
from app.progress_email import ProgressEmails
from app.schemas import (
    CardPrefsOut,
    JourneyOut,
    LatestOut,
    LatestPartOut,
    OpenTaskOut,
    PartPausedIn,
    TaskReportIn,
    WeekClosedIn,
)
from app.summaries import SummaryService
from app.summary import card_preferences
from app.tombstone import forget_user, user_is_deleted
from app.weeks import WeekService

logger = logging.getLogger(__name__)
router = create_internal_router()


@router.post("/parts/paused", status_code=202)
def part_paused(payload: PartPausedIn, request: Request, background: BackgroundTasks) -> Response:
    """Answers 202 at once. The part is summarized after the answer (summarize_in_background)."""
    background.add_task(
        summarize_in_background,
        request.app.state.summaries,
        payload.user_id,
        payload.part_id,
        payload.week_id,
    )
    return Response(status_code=202)


@router.post("/weeks/closed", status_code=202)
def week_closed(payload: WeekClosedIn, request: Request, background: BackgroundTasks) -> Response:
    """Answers 202 at once. The week is closed after the answer (close_week_in_background)."""
    background.add_task(
        close_week_in_background, request.app.state.weeks, payload.user_id, payload.week_id
    )
    return Response(status_code=202)


def summarize_in_background(
    summaries: SummaryService, user_id: uuid.UUID, part_id: uuid.UUID, week_id: uuid.UUID
) -> None:
    """A failed summary is logged and left for the heartbeat, which retries it."""
    try:
        summaries.summarize(user_id=user_id, part_id=part_id, week_id=week_id)
    except Exception as exc:
        logger.warning("part summary failed, the heartbeat will retry (%s)", type(exc).__name__)


def close_week_in_background(weeks: WeekService, user_id: uuid.UUID, week_id: uuid.UUID) -> None:
    """A failed close is logged and left for the heartbeat, which retries it."""
    try:
        weeks.close(user_id=user_id, week_id=week_id)
    except Exception as exc:
        logger.warning("week close failed, the heartbeat will retry (%s)", type(exc).__name__)


@router.post("/users/{user_id}/progress-email", status_code=202)
def progress_email(user_id: uuid.UUID, request: Request, background: BackgroundTasks) -> Response:
    """Answers 202 at once. The progress email is built and sent after the answer."""
    background.add_task(progress_in_background, request.app.state.progress, user_id)
    return Response(status_code=202)


def progress_in_background(progress: ProgressEmails, user_id: uuid.UUID) -> None:
    """A failure is logged only (its type). Nothing is retried here: a period whose row was not
    stored can be asked for again, and a stored row that did not send is retried by the heartbeat.
    """
    try:
        outcome = progress.request(user_id)
    except Exception as exc:
        logger.warning("progress email failed (%s)", type(exc).__name__)
        return
    logger.info("progress email: %s", outcome.value)


@router.get("/users/{user_id}/latest", response_model=LatestOut)
def latest(user_id: uuid.UUID, request: Request) -> LatestOut:
    """What the next talk may start from. Nulls when there is no part summary or no open task."""
    with Session(request.app.state.engine) as session:
        part = session.scalars(
            select(PartSummary)
            .where(PartSummary.user_id == user_id)
            .order_by(PartSummary.created_at.desc(), PartSummary.id)
            .limit(1)
        ).first()
        task = session.scalars(
            select(WeekTask)
            .where(WeekTask.user_id == user_id, WeekTask.status == "open")
            .order_by(WeekTask.created_at.desc(), WeekTask.id)
            .limit(1)
        ).first()
    return LatestOut(
        part=None if part is None else LatestPartOut(topics=part.topics, feelings=part.feelings),
        task=None if task is None else OpenTaskOut(week_id=task.week_id, text=task.text),
    )


@router.get("/users/{user_id}/card-prefs", response_model=CardPrefsOut)
def card_prefs(user_id: uuid.UUID, request: Request) -> CardPrefsOut:
    """The user's own card preferences, from all their part summaries (the latest decides).
    Empty for a user who is being deleted, or has no summaries."""
    if user_is_deleted(request.app.state.engine, user_id):
        return CardPrefsOut(helped=[], not_helped=[])
    with Session(request.app.state.engine) as session:
        parts = session.scalars(
            select(PartSummary)
            .where(PartSummary.user_id == user_id)
            .order_by(PartSummary.created_at, PartSummary.id)
        ).all()
    prefs = card_preferences(parts)
    return CardPrefsOut(helped=prefs.helped, not_helped=prefs.not_helped)


@router.patch("/weeks/{week_id}/task", status_code=204)
def report_task(week_id: uuid.UUID, payload: TaskReportIn, request: Request) -> Response:
    """How the week's task went: the status, and the user's own words. 404 when the week has no
    task (a week whose talk agreed none)."""
    with Session(request.app.state.engine) as session:
        task = session.scalar(select(WeekTask).where(WeekTask.week_id == week_id))
        if task is None:
            raise HTTPException(status_code=404, detail="No task for this week")
        task.status = payload.status
        task.user_report = payload.user_report
        session.commit()
    return Response(status_code=204)


@router.get("/users/{user_id}/journey", response_model=JourneyOut)
def journey(user_id: uuid.UUID, request: Request) -> JourneyOut:
    """Per week: the feelings, the topics and the task. Empty for a user who is being deleted."""
    return JourneyOut(weeks=journey_for_user(request.app.state.engine, user_id))


@router.delete("/users/{user_id}/weeks/{week_id}", status_code=204)
def delete_week(user_id: uuid.UUID, week_id: uuid.UUID, request: Request) -> None:
    """Removes one week's part summaries, week summary and task. An unknown week is a 204 too."""
    forget_week(request.app.state.engine, user_id, week_id)


@router.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: uuid.UUID, request: Request) -> None:
    """Removes what insight-service holds for the user and writes the tombstone, in one step.
    An unknown user is a 204 too, and so is a second delete."""
    forget_user(request.app.state.engine, user_id, datetime.now(UTC))
