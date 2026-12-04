"""Deleting an account: the steps behind DELETE /me. Routes only map results to HTTP.

The order is the contract:
1. start: the password is checked, then deleting_at is set. From then on every write is refused.
2. delete_elsewhere: knowledge-service and insight-service delete their copies, in parallel.
   A failure or a timeout raises DeletionUnavailable. Nothing local is removed yet and the user row
   stays, so the same request can be sent again.
3. delete_here: the memory namespace, the checkpoints of the user's week threads, then the session
   rows (citations, risk alerts, parts, weeks) and the user row last.
Each step can run again after a failure: the deletes match nothing the second time.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.clock import Clock
from app.db import Citation, Part, RiskAlert, User, Week
from app.insight_client import InsightClient
from app.knowledge_client import KnowledgeClient
from app.memories import MemoryService
from app.security import verify_password
from app.settings import Settings

logger = logging.getLogger(__name__)

RETRY_MESSAGE = "Please try again in a moment"


class WrongPassword(Exception):
    pass


class DeletionUnavailable(Exception):
    """knowledge-service or insight-service failed or timed out. The user row is still there."""


class AccountDeletion:
    def __init__(
        self,
        *,
        session: Session,
        clock: Clock,
        settings: Settings,
        memories: MemoryService,
        checkpointer: BaseCheckpointSaver,
        knowledge: KnowledgeClient,
        insight: InsightClient,
    ) -> None:
        self._session = session
        self._clock = clock
        self._settings = settings
        self._memories = memories
        self._checkpointer = checkpointer
        self._knowledge = knowledge
        self._insight = insight

    def start(self, user: User, password: str) -> None:
        """Checks the password, then marks the account as being deleted. Logging in still works."""
        if not verify_password(password, user.password_hash):
            raise WrongPassword()
        if user.deleting_at is None:  # keep the first moment on a retry
            user.deleting_at = self._clock()
            self._session.commit()

    def delete_elsewhere(self, user: User) -> None:
        """Asks both services at once. Each call must answer within DELETE_TIMEOUT_S."""
        # Read here, on the request's thread: after a commit the ORM object is expired, and reading
        # it from a worker thread would reach for the session from the wrong thread.
        user_id = user.id
        timeout_s = self._settings.delete_timeout_s
        calls: list[Callable[[], Any]] = [
            lambda: self._knowledge.delete_user(str(user_id), timeout_s=timeout_s),
            lambda: self._insight.delete_user(user_id, timeout_s=timeout_s),
        ]
        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            futures = [pool.submit(call) for call in calls]
        # The pool waited for both, so one failure never cancels the other delete.
        errors = [error for error in (f.exception() for f in futures) if error is not None]
        for error in errors:
            logger.warning("account delete failed in another service (%s)", type(error).__name__)
        if errors:
            raise DeletionUnavailable()

    def delete_here(self, user: User) -> None:
        """Everything this service holds. The user row goes last, so a retry can still find it."""
        user_part_ids = (
            select(Part.id).join(Week, Part.week_id == Week.id).where(Week.user_id == user.id)
        )
        thread_ids = self._session.scalars(
            select(Part.langgraph_thread_id)
            .join(Week, Part.week_id == Week.id)
            .where(Week.user_id == user.id)
            .distinct()
        ).all()

        self._memories.delete_all(user.id)
        for thread_id in thread_ids:
            self._checkpointer.delete_thread(thread_id)

        self._session.execute(delete(Citation).where(Citation.part_id.in_(user_part_ids)))
        self._session.execute(delete(RiskAlert).where(RiskAlert.user_id == user.id))
        self._session.execute(delete(Part).where(Part.id.in_(user_part_ids)))
        self._session.execute(delete(Week).where(Week.user_id == user.id))
        self._session.execute(delete(User).where(User.id == user.id))
        self._session.commit()
