"""Session cookie and the current_user dependency. Later endpoints depend on current_user.

The cookie is httpOnly, SameSite=Lax, lasts 7 days, and is Secure only when COOKIE_SECURE is on.
There is no Authorization header path: the cookie is the only way in.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response
from wingmate_common import ApiError

from app.db import User
from app.deps import SessionDep
from app.security import SESSION_TTL, InvalidSession, issue_token, user_id_from_token

SESSION_COOKIE = "wingmate_session"
_EXPIRED_OR_INVALID = "Session is invalid or has expired"


def set_session_cookie(request: Request, response: Response, user: User) -> None:
    settings = request.app.state.settings
    token = issue_token(user.id, settings.jwt_secret, request.app.state.clock())
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


def clear_session_cookie(request: Request, response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        httponly=True,
        samesite="lax",
        secure=request.app.state.settings.cookie_secure,
    )


def current_user(request: Request, session: SessionDep) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Not signed in")
    try:
        user_id = user_id_from_token(
            token, request.app.state.settings.jwt_secret, request.app.state.clock()
        )
    except InvalidSession as exc:
        raise HTTPException(status_code=401, detail=_EXPIRED_OR_INVALID) from exc
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail=_EXPIRED_OR_INVALID)
    return user


CurrentUser = Annotated[User, Depends(current_user)]

ACCOUNT_DELETING = "account is being deleted"
# Its own code: a 409 for a deletion is not the crisis conflict (in_crisis) nor any other 409.
ACCOUNT_DELETING_CODE = "account_deleting"


def writable_user(user: CurrentUser) -> User:
    """Every write takes this instead of current_user: once deleting starts, nothing is written."""
    if user.deleting_at is not None:
        raise ApiError(409, ACCOUNT_DELETING_CODE, ACCOUNT_DELETING)
    return user


WritableUser = Annotated[User, Depends(writable_user)]
