"""The delete tombstone, and the lock that makes it hold.

An account delete removes the user's rows and writes a tombstone for the user, in one transaction
that holds the user's advisory lock. Every write for the user takes the same lock in its own
transaction and checks the tombstone there. So a write that starts before the delete waits for it
and then sees the tombstone, and a write that starts after the delete finds it. No row for a deleted
user can appear afterwards, whichever order the requests arrive in.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import delete, exists, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlalchemy.sql.expression import Executable

from app.db import DeletedUser, EmailOutbox, PartSummary, WeekSummary, WeekTask

# The tables that hold one user's rows. The delete removes them all.
USER_TABLES = (PartSummary, WeekTask, WeekSummary, EmailOutbox)


class Write(StrEnum):
    INSERTED = "inserted"  # the first statement inserted a row, and the others ran with it
    CONFLICT = "conflict"  # the first statement found a row already there: nothing was written
    DELETED = "deleted"  # the user is tombstoned: nothing was written


def user_lock_key(user_id: uuid.UUID) -> int:
    """A bigint for the advisory lock. Two users that share a key only wait for each other."""
    return int.from_bytes(user_id.bytes[:8], "big", signed=True)


def lock_user(session: Session, user_id: uuid.UUID) -> None:
    """Holds the user's lock until the session's transaction ends."""
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": user_lock_key(user_id)})


def is_deleted(session: Session, user_id: uuid.UUID) -> bool:
    return bool(session.scalar(select(exists().where(DeletedUser.user_id == user_id))))


def user_is_deleted(engine: Engine, user_id: uuid.UUID) -> bool:
    """A read for the early checks. The writes check again under the lock (write_unless_deleted)."""
    with Session(engine) as session:
        return is_deleted(session, user_id)


def write_unless_deleted(engine: Engine, user_id: uuid.UUID, *statements: Executable) -> Write:
    """Runs the statements in one transaction, under the user's lock, unless the user is deleted.

    Each statement should end with RETURNING, so a returned row means it inserted. The first
    statement is the gate: if it inserts nothing (a conflict), the transaction is rolled back and
    the result is CONFLICT. The others run with it, or not at all.
    """
    with Session(engine) as session:
        lock_user(session, user_id)
        if is_deleted(session, user_id):
            return Write.DELETED  # the session closes without a commit: nothing is written
        for index, statement in enumerate(statements):
            returned = session.execute(statement).scalar_one_or_none()
            if index == 0 and returned is None:
                return Write.CONFLICT
        session.commit()
        return Write.INSERTED


def forget_user(engine: Engine, user_id: uuid.UUID, now: datetime) -> None:
    """The account delete for insight-service: the user's rows go, and the tombstone is written,
    in one transaction. Calling it again for the same user changes nothing."""
    with Session(engine) as session:
        lock_user(session, user_id)
        for table in USER_TABLES:
            session.execute(delete(table).where(table.user_id == user_id))
        session.execute(
            insert(DeletedUser)
            .values(user_id=user_id, deleted_at=now)
            .on_conflict_do_nothing(index_elements=["user_id"])
        )
        session.commit()
