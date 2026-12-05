"""The /internal API that other Wingmate services call. Every route needs the shared token.

wingmate_common checks the token once for the whole router: a missing or wrong token is a 404.
The routes are left out of Swagger.
"""

from __future__ import annotations

import uuid

from fastapi import HTTPException, Request
from wingmate_common import create_internal_router

from app.db import User
from app.deps import SessionDep
from app.memories import MemoryUnavailable, NewFact
from app.schemas import NewFactsIn

router = create_internal_router()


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
    facts = [NewFact(kind=fact.kind, text=fact.text) for fact in payload.facts]
    try:
        request.app.state.memories.write_facts(user_id, facts)
    except MemoryUnavailable as exc:
        raise HTTPException(status_code=503, detail="Memory is unavailable right now") from exc
