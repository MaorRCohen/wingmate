"""insight-service's /internal API: routes only other Wingmate services call.

Every route needs the shared token. wingmate_common checks it once for the whole router.
The delete removes the user's rows from every insight table. It answers 204 for a user it has never
seen, so account delete can call every service the same way.
"""

from __future__ import annotations

import uuid

from fastapi import Request
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db import PartSummary, WeekSummary, WeekTask
from wingmate_common import create_internal_router

router = create_internal_router()

USER_TABLES = (PartSummary, WeekTask, WeekSummary)


@router.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: uuid.UUID, request: Request) -> None:
    """Removes what insight-service holds for the user. An unknown user is a 204 too."""
    with Session(request.app.state.engine) as session:
        for table in USER_TABLES:
            session.execute(delete(table).where(table.user_id == user_id))
        session.commit()
