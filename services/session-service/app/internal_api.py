"""The /internal API that other Wingmate services call. Every route needs the shared token.

wingmate_common checks the token once for the whole router: a missing or wrong token is a 404.
The routes are left out of Swagger.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, Request
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from sqlalchemy import select
from wingmate_common import create_internal_router

from app.agent.graph import text_of
from app.db import Part, User, Week
from app.deps import SessionDep
from app.memories import SOURCE_CONVERSATION, SOURCE_USER, MemoryUnavailable, NewFact
from app.schemas import (
    CitedCardOut,
    NewFactsIn,
    PartTranscriptOut,
    PausedPartOut,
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


@router.get("/parts/paused", response_model=list[PausedPartOut])
def paused_parts(since: datetime, session: SessionDep) -> list[PausedPartOut]:
    """The parts paused or closed at or after `since`, oldest first: insight-service's heartbeat.

    A part of a user who is being deleted is left out. A naive `since` is read as UTC.
    """
    if since.tzinfo is None:
        since = since.replace(tzinfo=UTC)
    rows = session.execute(
        select(Part.id, Part.week_id, Week.user_id)
        .join(Week, Week.id == Part.week_id)
        .join(User, User.id == Week.user_id)
        .where(
            Part.status.in_(("paused", "closed")),
            Part.ended_at >= since,
            User.deleting_at.is_(None),
        )
        .order_by(Part.ended_at, Part.id)
    ).all()
    return [
        PausedPartOut(user_id=user_id, part_id=part_id, week_id=week_id)
        for part_id, week_id, user_id in rows
    ]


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
