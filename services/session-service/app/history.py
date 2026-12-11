"""Conversation history (FR12): list the weeks, read one week's conversation, delete it.

Weeks come from the database. A week's messages come from its LangGraph thread. Only the user's
own weeks are reachable: any other week is "not found". Deleting keeps the week row, so the budget
stays. A delete also removes the week's journey details in insight-service (its summaries and task),
first: when that fails, nothing here is deleted and the caller can try again.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.agent.graph import text_of
from app.agent.verify import strip_memory_markers
from app.budget import minutes_used_of
from app.db import Citation, Part, User, Week
from app.insight_client import InsightClient, InsightUnavailable


class WeekNotFound(Exception):
    """No week with that id belongs to this user."""


class HistoryUnavailable(Exception):
    """insight-service could not delete the week's journey details. Nothing here was deleted."""


@dataclass(frozen=True)
class WeekSummary:
    week_id: uuid.UUID
    starts_on: date
    minutes_used: int  # the budget less the minutes left (app.budget.minutes_used_of)
    parts: int


@dataclass(frozen=True)
class HistoryMessage:
    role: str  # "user" or "assistant"
    text: str
    created_at: datetime
    citations: list[dict[str, Any]] = field(default_factory=list)  # the sources a reply cited


class HistoryService:
    def __init__(
        self,
        session: Session,
        graph: Any,
        checkpointer: BaseCheckpointSaver,
        insight: InsightClient,
        *,
        delete_timeout_s: float,
    ) -> None:
        self._session = session
        self._graph = graph
        self._checkpointer = checkpointer
        self._insight = insight
        self._delete_timeout_s = delete_timeout_s

    def weeks(self, user: User) -> list[WeekSummary]:
        rows = self._session.execute(
            select(Week, func.count(Part.id))
            .outerjoin(Part, Part.week_id == Week.id)
            .where(Week.user_id == user.id)
            .group_by(Week.id)
            .order_by(Week.starts_on.desc())
        ).all()
        return [
            WeekSummary(
                week_id=week.id,
                starts_on=week.starts_on,
                minutes_used=minutes_used_of(week.seconds_used),
                parts=parts,
            )
            for week, parts in rows
        ]

    def messages(self, user: User, week_id: uuid.UUID) -> list[HistoryMessage]:
        """Read-only: asks the graph for the saved state and never writes to the thread."""
        thread_id = self._thread_id(self._owned_week(user, week_id))
        if thread_id is None:
            return []
        state = self._graph.get_state({"configurable": {"thread_id": thread_id}})
        messages: list[HistoryMessage] = []
        for message in state.values.get("messages", []):
            if isinstance(message, HumanMessage):
                role = "user"
            elif isinstance(message, AIMessage):
                role = "assistant"
            else:
                continue
            text = text_of(message)
            if role == "assistant":
                # A reply saved before the memory-marker rule may still carry [M1]: never shown.
                text = strip_memory_markers(text)
            messages.append(
                HistoryMessage(
                    role=role,
                    text=text,
                    created_at=datetime.fromisoformat(message.additional_kwargs["created_at"]),
                    citations=message.additional_kwargs.get("citations", []),
                )
            )
        return messages

    def delete_conversation(self, user: User, week_id: uuid.UUID) -> None:
        week = self._owned_week(user, week_id)
        try:
            # First, and alone: when insight-service fails, the conversation is still here.
            self._insight.delete_week(user.id, week.id, timeout_s=self._delete_timeout_s)
        except InsightUnavailable as exc:
            raise HistoryUnavailable() from exc
        thread_id = self._thread_id(week)
        # The citation rows go with the conversation they came from. The week row stays.
        self._session.execute(
            delete(Citation).where(
                Citation.part_id.in_(select(Part.id).where(Part.week_id == week.id))
            )
        )
        self._session.commit()
        if thread_id is not None:
            self._checkpointer.delete_thread(thread_id)

    def _owned_week(self, user: User, week_id: uuid.UUID) -> Week:
        week = self._session.scalar(select(Week).where(Week.id == week_id, Week.user_id == user.id))
        if week is None:
            raise WeekNotFound()
        return week

    def _thread_id(self, week: Week) -> str | None:
        """The week's thread, shared by all its parts. None when the week has no parts yet."""
        return self._session.scalar(
            select(Part.langgraph_thread_id).where(Part.week_id == week.id).limit(1)
        )
