"""insight-service's /internal API: routes only other Wingmate services call.

Every route needs the shared token. wingmate_common checks it once for the whole router.
Nothing is stored yet (PR 6 adds the summaries), so the delete has nothing to remove. It exists so
that account delete reaches every service, and it answers the same way for a user it has never seen.
"""

from __future__ import annotations

import uuid

from wingmate_common import create_internal_router

router = create_internal_router()


@router.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: uuid.UUID) -> None:
    """Removes what insight-service holds for the user. An unknown user is a 204 too."""
