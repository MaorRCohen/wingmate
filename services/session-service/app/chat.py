"""One chat turn: the budget counts the message, then the graph decides and answers.

Order matters. The budget counts the message first, so the time before a crisis still counts. Then
the graph runs safety and either the stop text or one model reply, and the crisis rules record the
outcome. A message that uses up the week's budget is reported in the reply and to insight-service.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Literal

from langchain_core.messages import HumanMessage
from sqlalchemy.orm import Session

from app.budget import ACTIVE, Budget, PartNotActive
from app.clock import Clock
from app.db import User
from app.insight_client import InsightClient
from app.safety.classifier import Level
from app.safety.crisis import CrisisService
from app.safety.decision import Action, Assessment
from app.tracing import RISK_SCORES, ChatRun, Tracing

logger = logging.getLogger(__name__)


class CheckInRequired(Exception):
    """The part is in crisis. Only a check-in clears it."""


@dataclass(frozen=True)
class ChatResult:
    kind: Literal["reply", "stop"]
    text: str
    show_discreet_line: bool = False
    minutes_left: int = 0
    week_closed: bool = False


class ChatService:
    def __init__(
        self,
        *,
        session: Session,
        clock: Clock,
        budget: Budget,
        crisis: CrisisService,
        graph: Any,
        insight: InsightClient,
        tracing: Tracing,
    ) -> None:
        self._session = session
        self._clock = clock
        self._budget = budget
        self._crisis = crisis
        self._graph = graph
        self._insight = insight
        self._tracing = tracing

    def send(self, user: User, part_id: uuid.UUID, text: str) -> ChatResult:
        """Raises PartNotFound or PartNotActive, or CheckInRequired while the part is in crisis."""
        part = self._budget.part_for_user(user, part_id)
        if part.status != ACTIVE:
            raise PartNotActive()
        if part.crisis_since is not None:
            raise CheckInRequired()

        careful_mode = part.careful_mode
        week_closed = self._budget.record_message(part)
        now = self._clock()
        message = HumanMessage(content=text, additional_kwargs={"created_at": now.isoformat()})
        run = self._tracing.start_run(user, part.week_id)
        with run.attributes():
            state = self._graph.invoke(
                {"messages": [message], "careful_mode": careful_mode},
                config={
                    "configurable": {"thread_id": part.langgraph_thread_id},
                    "callbacks": run.callbacks,
                },
            )
        level = Level(state["level"]) if state["level"] is not None else None
        assessment = Assessment(action=Action(state["action"]), level=level)
        self._crisis.record_outcome(user, part, assessment)
        self._record_scores(run, assessment)
        if week_closed:
            self._tell_insight_week_closed(user, part.week_id)

        if assessment.action is Action.STOP:
            return ChatResult(kind="stop", text=state["reply"])
        return ChatResult(
            kind="reply",
            text=state["reply"],
            show_discreet_line=careful_mode or level is Level.HISTORY,
            minutes_left=self._budget.status(user).minutes_left,
            week_closed=week_closed,
        )

    def _record_scores(self, run: ChatRun, assessment: Assessment) -> None:
        """Numbers only. A failed classifier has no risk level, so no risk_level score then."""
        if assessment.level is not None:
            run.score("risk_level", RISK_SCORES[assessment.level])
        run.score("stopped", int(assessment.action is Action.STOP))
        run.score("has_citation", 0)  # citations come with step 7
        run.score("n_sources", 0)  # sources come with step 7

    def _tell_insight_week_closed(self, user: User, week_id: uuid.UUID) -> None:
        # Best effort, like the pause notice: the week is already closed, and insight-service
        # can catch up later.
        try:
            self._insight.week_closed(user_id=user.id, week_id=week_id)
        except Exception:
            logger.exception("insight-service was not told that week %s closed", week_id)
