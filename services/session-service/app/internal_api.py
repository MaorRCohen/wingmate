"""The /internal API that other Wingmate services call. Every route needs the shared token.

wingmate_common checks the token once for the whole router: a missing or wrong token is a 404.
The routes are left out of Swagger.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Request
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from sqlalchemy import func, select
from wingmate_common import create_internal_router

from app.agent.graph import text_of
from app.budget import WEEK_BUDGET_SECONDS, week_window
from app.db import Part, User, Week
from app.deps import SessionDep
from app.memories import SOURCE_CONVERSATION, SOURCE_USER, MemoryUnavailable, NewFact
from app.schemas import (
    CitedCardOut,
    ClosedWeekOut,
    EmailOut,
    NewFactsIn,
    PartTranscriptOut,
    PausedPartOut,
    ReminderCandidateOut,
    TranscriptMessageOut,
)

router = create_internal_router()

# The source a fact's `source` value means when it is stored.
FACT_SOURCES = {"conversation": SOURCE_CONVERSATION, "user": SOURCE_USER}


@router.post("/users/{user_id}/memories", status_code=204)
def write_memories(
    user_id: uuid.UUID, payload: NewFactsIn, request: Request, session: SessionDep
) -> None:
    """insight-service's facts about one user: each one is added, or replaces a near repeat.

    A user who is being deleted is treated as missing: nothing is written for them.
    """
    user = session.get(User, user_id)
    if user is None or user.deleting_at is not None:
        raise HTTPException(status_code=404, detail="User not found")
    facts = [
        NewFact(kind=fact.kind, text=fact.text, source=FACT_SOURCES[fact.source])
        for fact in payload.facts
    ]
    try:
        request.app.state.memories.write_facts(user_id, facts)
    except MemoryUnavailable as exc:
        raise HTTPException(status_code=503, detail="Memory is unavailable right now") from exc


def _utc(moment: datetime) -> datetime:
    """A naive time is read as UTC."""
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment


@router.get("/parts/paused", response_model=list[PausedPartOut])
def paused_parts(
    session: SessionDep,
    since: datetime | None = None,
    week_id: uuid.UUID | None = None,
) -> list[PausedPartOut]:
    """The parts paused or closed, oldest first. insight-service asks two ways:

    - since: the parts ended at or after that time (the heartbeat's window).
    - week_id: the parts of one week (a week close makes sure each of them has a summary).
    At least one of the two is needed. A part of a user who is being deleted is left out.
    """
    if since is None and week_id is None:
        raise HTTPException(status_code=422, detail="Give since, week_id, or both")
    statement = (
        select(Part.id, Part.week_id, Week.user_id)
        .join(Week, Week.id == Part.week_id)
        .join(User, User.id == Week.user_id)
        .where(Part.status.in_(("paused", "closed")), User.deleting_at.is_(None))
        .order_by(Part.ended_at, Part.id)
    )
    if since is not None:
        statement = statement.where(Part.ended_at >= _utc(since))
    if week_id is not None:
        statement = statement.where(Part.week_id == week_id)
    return [
        PausedPartOut(user_id=user_id, part_id=part_id, week_id=week)
        for part_id, week, user_id in session.execute(statement).all()
    ]


@router.get("/weeks/closed", response_model=list[ClosedWeekOut])
def closed_weeks(since: datetime, session: SessionDep) -> list[ClosedWeekOut]:
    """The weeks whose budget was used up at or after `since`, oldest first (the heartbeat).

    A week of a user who is being deleted is left out. A naive `since` is read as UTC.
    """
    rows = session.execute(
        select(Week.id, Week.user_id)
        .join(User, User.id == Week.user_id)
        .where(
            Week.closed_at.is_not(None), Week.closed_at >= _utc(since), User.deleting_at.is_(None)
        )
        .order_by(Week.closed_at, Week.id)
    ).all()
    return [ClosedWeekOut(user_id=user_id, week_id=week_id) for week_id, user_id in rows]


@router.get("/parts/{part_id}/transcript", response_model=PartTranscriptOut)
def part_transcript(part_id: uuid.UUID, request: Request, session: SessionDep) -> PartTranscriptOut:
    """One part's messages, oldest first, for insight-service to summarize when the part ends.

    The week's conversation is one thread, so the part's messages are the ones stamped with its id.
    Read-only: nothing is written here.
    """
    part = session.get(Part, part_id)
    if part is None:
        raise HTTPException(status_code=404, detail="Part not found")
    week = session.get(Week, part.week_id)
    config = {"configurable": {"thread_id": part.langgraph_thread_id}}
    values = request.app.state.graph.get_state(config).values
    messages = [
        _transcript_message(message)
        for message in values.get("messages", [])
        if message.additional_kwargs.get("part_id") == str(part_id)
        and isinstance(message, HumanMessage | AIMessage)
    ]
    return PartTranscriptOut(
        user_id=week.user_id,
        week_id=part.week_id,
        status=part.status,
        messages=messages,
        agreed_task=values.get("agreed_task") or None,
    )


@router.get("/reminder-candidates", response_model=list[ReminderCandidateOut])
def reminder_candidates(request: Request, session: SessionDep) -> list[ReminderCandidateOut]:
    """The users who turned reminder emails on, with what insight-service's reminder rules need.

    Read-only: no week row is created here, so a user with no week yet reads as 50 minutes left.
    A user who is being deleted is left out. No email address is in the answer (see user_email).
    """
    now = request.app.state.clock()
    zone = ZoneInfo(request.app.state.settings.week_timezone)
    users = session.scalars(
        select(User)
        .where(User.reminder_consent.is_(True), User.deleting_at.is_(None))
        .order_by(User.created_at, User.id)
    ).all()
    candidates = []
    for user in users:
        window = week_window(user.created_at, now, zone)
        seconds_used = session.scalar(
            select(Week.seconds_used).where(
                Week.user_id == user.id, Week.starts_on == window.starts_on
            )
        )
        last_message = session.scalar(
            select(func.max(Part.last_activity_at))
            .select_from(Part)
            .join(Week, Week.id == Part.week_id)
            .where(Week.user_id == user.id)
        )
        candidates.append(
            ReminderCandidateOut(
                user_id=user.id,
                registered_at=user.created_at,
                last_conversation_at=last_message,
                minutes_left=max(0, WEEK_BUDGET_SECONDS - (seconds_used or 0)) // 60,
                next_reset_at=window.next_reset_at,
            )
        )
    return candidates


@router.get("/users/{user_id}/email", response_model=EmailOut)
def user_email(
    user_id: uuid.UUID,
    session: SessionDep,
    purpose: Literal["reminder", "progress"],
) -> EmailOut:
    """The address of a user, for one purpose. insight-service asks at send time, never keeps it.

    - reminder: only for a user with reminder_consent. 404 for anyone else: reminders off, an
      unknown user, or a user being deleted.
    - progress: only for a user who asked for a progress email (POST /me/progress-email). 404 for
      anyone else, and for a user being deleted.
    Any other purpose is a 422.
    """
    user = session.get(User, user_id)
    if user is None or user.deleting_at is not None:
        raise HTTPException(status_code=404, detail="No email for this user")
    if purpose == "progress" and user.progress_email_consent_at is None:
        raise HTTPException(status_code=404, detail="No email for this user")
    if purpose == "reminder" and not user.reminder_consent:
        raise HTTPException(status_code=404, detail="No email for this user")
    return EmailOut(email=user.email)


def _transcript_message(message: BaseMessage) -> TranscriptMessageOut:
    extra = message.additional_kwargs
    if isinstance(message, HumanMessage):
        return TranscriptMessageOut(
            role="user",
            text=text_of(message),
            at=extra.get("created_at"),
            reaction=extra.get("reaction"),
            cited_card_ids=[],
            cited_cards=[],
        )
    cards = [
        CitedCardOut(card_id=citation["card_id"], title=citation["title"])
        for citation in extra.get("citations", [])
        if citation.get("kind") == "research" and citation.get("card_id") is not None
    ]
    return TranscriptMessageOut(
        role="assistant",
        text=text_of(message),
        at=extra.get("created_at"),
        reaction=None,
        cited_card_ids=[card.card_id for card in cards],
        cited_cards=cards,
    )
