"""insight-service's /internal API: routes only other Wingmate services call.

Every route needs the shared token. wingmate_common checks it once for the whole router.
- The pause notice from session-service: answered 202 at once, and the summary runs after it.
- The delete removes the user's rows from every insight table. It answers 204 for a user it has
  never seen, so account delete can call every service the same way.
"""

from __future__ import annotations

import logging
import uuid

from fastapi import BackgroundTasks, Request, Response
from pydantic import BaseModel
from sqlalchemy import delete
from sqlalchemy.orm import Session
from wingmate_common import create_internal_router

from app.db import PartSummary, WeekSummary, WeekTask
from app.summaries import SummaryService

logger = logging.getLogger(__name__)
router = create_internal_router()

USER_TABLES = (PartSummary, WeekTask, WeekSummary)


class PartPausedIn(BaseModel):
    """session-service's pause notice, exactly as its insight client sends it."""

    user_id: uuid.UUID
    part_id: uuid.UUID
    week_id: uuid.UUID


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


def summarize_in_background(
    summaries: SummaryService, user_id: uuid.UUID, part_id: uuid.UUID, week_id: uuid.UUID
) -> None:
    """A failed summary is logged and left for the heartbeat, which retries it."""
    try:
        summaries.summarize(user_id=user_id, part_id=part_id, week_id=week_id)
    except Exception as exc:
        logger.warning("part summary failed, the heartbeat will retry (%s)", type(exc).__name__)


@router.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: uuid.UUID, request: Request) -> None:
    """Removes what insight-service holds for the user. An unknown user is a 204 too."""
    with Session(request.app.state.engine) as session:
        for table in USER_TABLES:
            session.execute(delete(table).where(table.user_id == user_id))
        session.commit()
