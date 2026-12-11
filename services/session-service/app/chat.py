"""One chat turn: the graph answers within the deadline, and only then is the turn written.

The graph runs on a worker thread with what is left of CHAT_DEADLINE_S. Its checkpoint writes are
buffered, so a reply that misses the deadline leaves nothing behind: no checkpoint, no budget time.
A reply in time is written in this order: the budget counts the message (at its arrival time, so
the time before a crisis still counts), the buffered checkpoints are flushed, the crisis rules
record the outcome, and the citations are saved. A message that uses up the week's budget is
reported in the reply and to insight-service. Each cited source is a citation row for the part.
"""

from __future__ import annotations

import contextvars
import logging
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from sqlalchemy.orm import Session

from app.agent.deferred import DeferredCheckpointer
from app.budget import ACTIVE, Budget, PartInCrisis, PartNotActive
from app.clock import Clock
from app.db import Citation, Part, User
from app.depth import Depth
from app.insight_client import InsightClient
from app.listening import LISTENING_PHASES, Phase, Reaction
from app.safety.classifier import Level
from app.safety.crisis import CrisisService
from app.safety.decision import Action, Assessment
from app.time_notice import NOTICE_MINUTES, TimeNotice, time_notice
from app.tracing import EVIDENCE_SCORES, RISK_SCORES, ChatRun, Tracing
from app.week_end import week_end_message

logger = logging.getLogger(__name__)

# Worker threads for graph runs. A run that misses its deadline keeps its worker until it ends.
GRAPH_WORKERS = 16


TOO_SLOW_MESSAGE = "Taking too long, please try again"
# Shown when the model failed twice. Hebrew: the app shows it as it is.
MODEL_BUSY_MESSAGE = "משהו השתבש, אפשר לנסות שוב"


class ChatTooSlow(Exception):
    """The reply did not finish within CHAT_DEADLINE_S. Nothing was written for the message."""


@dataclass(frozen=True)
class ChatResult:
    kind: Literal["reply", "stop"]
    text: str
    show_discreet_line: bool = False
    minutes_left: int = 0
    week_closed: bool = False
    citations: list[dict[str, Any]] = field(default_factory=list)
    week_end_message: str | None = None  # only when this reply closed the week by budget
    time_notice: TimeNotice | None = None  # the one-time notice, when this reply is the first at 10


def prefs_from(body: object) -> dict[str, list[int]]:
    """insight-service's card-prefs answer, as the graph keeps it: whole card ids only. A broken
    answer gives no preferences."""
    empty: dict[str, list[int]] = {"helped": [], "not_helped": []}
    if not isinstance(body, dict):
        return empty

    def ids(key: str) -> list[int]:
        found = body.get(key) or []
        if not isinstance(found, list):
            return []
        return [item for item in found if isinstance(item, int) and not isinstance(item, bool)]

    return {"helped": ids("helped"), "not_helped": ids("not_helped")}


def opening_from(latest: object) -> dict[str, Any] | None:
    """insight-service's /latest answer, as the graph keeps it. None when there is nothing to start
    from, or the answer is not the shape expected (a broken answer means no background)."""
    if not isinstance(latest, dict):
        return None
    part = latest.get("part") if isinstance(latest.get("part"), dict) else {}
    task = latest.get("task") if isinstance(latest.get("task"), dict) else {}
    topics = str(part.get("topics") or "").strip()
    feelings = [str(item) for item in part.get("feelings") or []]
    task_text = str(task.get("text") or "").strip()
    if not (topics or feelings or task_text):
        return None
    return {"topics": topics, "feelings": feelings, "task": task_text or None}


class ChatService:
    def __init__(
        self,
        *,
        session: Session,
        clock: Clock,
        budget: Budget,
        crisis: CrisisService,
        build_graph: Callable[[BaseCheckpointSaver], Any],
        checkpointer: BaseCheckpointSaver,
        pool: ThreadPoolExecutor,
        deadline_s: float,
        insight: InsightClient,
        tracing: Tracing,
        latest_timeout_s: float = 2.0,
    ) -> None:
        self._session = session
        self._clock = clock
        self._budget = budget
        self._crisis = crisis
        self._build_graph = build_graph
        self._checkpointer = checkpointer
        self._pool = pool
        self._deadline_s = deadline_s
        self._insight = insight
        self._latest_timeout_s = latest_timeout_s
        self._tracing = tracing

    def send(self, user: User, part_id: uuid.UUID, text: str) -> ChatResult:
        """Raises PartNotFound or PartNotActive, PartInCrisis while in crisis, ChatTooSlow, or
        ModelBusy when the model failed. A turn that raises writes nothing."""
        started = time.monotonic()
        part = self._budget.part_for_user(user, part_id)
        if part.status != ACTIVE:
            raise PartNotActive()
        if part.crisis_since is not None:
            raise PartInCrisis()

        careful_mode = part.careful_mode
        now = self._clock()
        message = HumanMessage(
            content=text,
            additional_kwargs={"created_at": now.isoformat(), "part_id": str(part.id)},
        )
        run = self._tracing.start_run(user, part.week_id)
        deferred = DeferredCheckpointer(self._checkpointer)
        graph = self._build_graph(deferred)
        graph_input: dict[str, Any] = {
            "messages": [message],
            "careful_mode": careful_mode,
            "user_id": str(user.id),
            "address_form": user.address_form,  # read for this message: a change applies at once
            "part_id": str(part.id),
            "wrap_up": self._last_minutes(user, part, now),
        }
        if part.last_activity_at is None:
            # The first message of a part: its next-talk background is taken once, here, and kept
            # in the graph state for the part. A failed or slow insight-service means none.
            graph_input["opening"] = self._opening(user)
            graph_input["opening_part"] = str(part.id)
            # The same moment and the same rule for the user's card preferences (see the search).
            graph_input["card_prefs"] = self._card_prefs(user)
            graph_input["card_prefs_part"] = str(part.id)
        remaining = self._deadline_s - (time.monotonic() - started)
        with run.attributes():
            state = self._run_before(
                remaining,
                graph,
                graph_input,
                {
                    "configurable": {"thread_id": part.langgraph_thread_id},
                    "callbacks": run.callbacks,
                },
            )

        # The reply made its deadline: from here the turn is written. Nothing above has been.
        week_closed = self._budget.record_message(part, at=now)
        deferred.flush()
        level = Level(state["level"]) if state["level"] is not None else None
        depth = Depth(state["depth"])
        needs_library = state["needs_library"]
        assessment = Assessment(
            action=Action(state["action"]),
            level=level,
            depth=depth,
            needs_library=needs_library,
        )
        self._crisis.record_outcome(user, part, assessment)
        citations: list[dict[str, Any]] = state["citations"]
        self._save_citations(part.id, citations, now)
        self._record_scores(
            run,
            assessment,
            n_sources=len(state["sources"]),
            cited_ids=[citation["id"] for citation in citations],
            cited_evidence_levels=[
                citation["evidence_level"]
                for citation in citations
                if citation["kind"] == "research"
            ],
            guard_blocked=state["guard_blocked"],
            guard_failed=state["guard_failed"],
            depth=depth,
            needs_library=needs_library,
            listen_phase=Phase(state["listen_phase"]) if state["listen_phase"] else None,
            gave_advice=state["gave_advice"],
            reaction=Reaction(state["reaction"]),
            n_listen_slots=len(state["listen_slots"]),
        )
        if week_closed:
            self._tell_insight_week_closed(user, part.week_id)
        if assessment.action is not Action.STOP:
            self._report_task(part, state)  # only a reply the user sees reports the task

        if assessment.action is Action.STOP:
            return ChatResult(kind="stop", text=state["reply"])
        # Distress before payment: once any safety alert is in this part (the alert just recorded
        # counts), the week-end message is held back. The help comes first.
        week_end = None
        if week_closed and not self._crisis.part_has_alert(part):
            week_end = week_end_message(self._budget.reset_weekday_for(user))
        minutes_left = self._budget.status(user).minutes_left
        return ChatResult(
            kind="reply",
            text=state["reply"],
            show_discreet_line=careful_mode or level is Level.HISTORY,
            minutes_left=minutes_left,
            week_closed=week_closed,
            citations=citations,
            week_end_message=week_end,
            time_notice=self._time_notice(user, part, week_closed, minutes_left),
        )

    def _last_minutes(self, user: User, part: Part, now: datetime) -> bool:
        """True when this message leaves the user within the last NOTICE_MINUTES of the week. Only
        for a user who is not Premium, and only when no risk alert is in the part: the agent then
        wraps the talk up."""
        return (
            not user.is_premium
            and self._budget.minutes_left_after(part, at=now) <= NOTICE_MINUTES
            and not self._crisis.part_has_alert(part)
        )

    def _time_notice(
        self, user: User, part: Part, week_closed: bool, minutes_left: int
    ) -> TimeNotice | None:
        """The notice, once a week, the first time the minutes left are NOTICE_MINUTES or less. Not
        for Premium users, and not on the reply that closes the week. Only a reply the user gets
        uses up the notice, so a stop does not."""
        if week_closed or user.is_premium or minutes_left > NOTICE_MINUTES:
            return None
        if not self._budget.claim_time_notice(part):
            return None
        return time_notice(after_alert=self._crisis.part_has_alert(part))

    def _run_before(
        self,
        timeout_s: float,
        graph: Any,
        graph_input: dict[str, Any],
        config: dict[str, Any],
    ) -> dict[str, Any]:
        """The graph's final state, if the run ends within timeout_s. Otherwise ChatTooSlow.

        The run goes to a worker thread with a copy of this request's context, so the trace
        attributes carry over. A run that misses the limit goes on until it ends, but its writes
        stay in the deferred buffer, which nobody flushes.
        """
        future = self._pool.submit(
            contextvars.copy_context().run, graph.invoke, graph_input, config=config
        )
        try:
            return future.result(timeout=max(timeout_s, 0.0))
        except FutureTimeout as exc:
            future.cancel()  # a run still queued for a worker never starts
            raise ChatTooSlow() from exc

    def _save_citations(
        self, part_id: uuid.UUID, citations: list[dict[str, Any]], now: datetime
    ) -> None:
        if not citations:
            return
        self._session.add_all(
            Citation(
                part_id=part_id,
                kind=citation["kind"],
                research_doc_id=citation.get("research_doc_id"),
                memory_key=citation.get("memory_key"),
                created_at=now,
            )
            for citation in citations
        )
        self._session.commit()

    def _record_scores(
        self,
        run: ChatRun,
        assessment: Assessment,
        *,
        n_sources: int,
        cited_ids: list[str],
        cited_evidence_levels: list[str],
        guard_blocked: bool,
        guard_failed: bool,
        depth: Depth,
        needs_library: bool,
        listen_phase: Phase | None,
        gave_advice: bool,
        reaction: Reaction,
        n_listen_slots: int,
    ) -> None:
        """Numbers only, plus the cited ids. A failed classifier has no risk level, so no score.
        One evidence_level score for the weakest cited research card (high 3, medium 2, low 1). No
        cited research card means no evidence_level score at all. One depth label and one
        needs_library score per response. The listen-first scores: early_solution (advice given
        while the persona is still listening), no_help on every response, and listen_slots (the
        slots heard so far) in a deep part."""
        run.label("depth", depth.value)
        run.score("needs_library", int(needs_library))
        run.score("no_help", int(reaction is Reaction.NO_HELP))
        if depth is Depth.DEEP:
            run.score("listen_slots", n_listen_slots)
        if listen_phase in LISTENING_PHASES:
            run.score("early_solution", int(gave_advice))
        if assessment.level is not None:
            run.score("risk_level", RISK_SCORES[assessment.level])
        run.score("classifier_failed", int(assessment.level is None))
        run.score("stopped", int(assessment.action is Action.STOP))
        run.score("guardrail_blocked", int(guard_blocked))
        run.score("guardrail_failed", int(guard_failed))
        known = [
            EVIDENCE_SCORES[level] for level in cited_evidence_levels if level in EVIDENCE_SCORES
        ]
        if known:
            run.score("evidence_level", min(known))  # the weakest cited research card
        run.score("has_citation", int(bool(cited_ids)))
        run.score("n_sources", n_sources)
        run.record_cited_ids(cited_ids)

    def _opening(self, user: User) -> dict[str, Any] | None:
        """The next-talk background from insight-service, or None. Never raises."""
        try:
            latest = self._insight.latest(user.id, timeout_s=self._latest_timeout_s)
        except Exception as exc:
            logger.warning("no next-talk context from insight-service (%s)", type(exc).__name__)
            return None
        return opening_from(latest)

    def _card_prefs(self, user: User) -> dict[str, list[int]]:
        """The user's helped and not-helped cards, or none. Never raises: the search goes on."""
        try:
            body = self._insight.card_prefs(user.id, timeout_s=self._latest_timeout_s)
        except Exception as exc:
            logger.warning("no card preferences from insight-service (%s)", type(exc).__name__)
            return {"helped": [], "not_helped": []}
        return prefs_from(body)

    def _report_task(self, part: Part, state: dict[str, Any]) -> None:
        """Sends the task report of a delivered reply to insight-service. Best effort: a failure
        is logged, and the reply stands."""
        status = state.get("task_report")
        if not status:
            return
        try:
            self._insight.report_task(
                week_id=part.week_id,
                status=status,
                user_report=state.get("task_report_text"),
            )
        except Exception as exc:
            logger.warning("insight-service did not get the task report (%s)", type(exc).__name__)

    def _tell_insight_week_closed(self, user: User, week_id: uuid.UUID) -> None:
        # Best effort, like the pause notice: the week is already closed, and insight-service
        # can catch up later.
        try:
            self._insight.week_closed(user_id=user.id, week_id=week_id)
        except Exception:
            logger.exception("insight-service was not told that week %s closed", week_id)
