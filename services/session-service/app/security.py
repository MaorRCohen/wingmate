"""Password hashing (argon2 via pwdlib) and session tokens (JWT, HS256).

A session token carries only the user id (sub) and times. It is sent only in an httpOnly cookie.
Without a secret nothing can be signed or verified, so every token is refused.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from functools import cache

import jwt
from pwdlib import PasswordHash

SESSION_TTL = timedelta(days=7)
JWT_ALGORITHM = "HS256"

_hasher = PasswordHash.recommended()


class InvalidSession(Exception):
    """The token is malformed, tampered with, signed by another key, or expired."""


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    return _hasher.verify(password, stored_hash)


@cache
def dummy_hash() -> str:
    """Lets a login for an unknown email cost the same as a real check (no timing hint)."""
    return _hasher.hash("synthetic-dummy-password-for-timing-only")


def issue_token(user_id: uuid.UUID, secret: str, now: datetime) -> str:
    if not secret:
        raise RuntimeError("JWT_SECRET is not set: cannot issue sessions")
    # Only sub and exp: PyJWT checks iat against the wall clock, not the injected one.
    payload = {"sub": str(user_id), "exp": int((now + SESSION_TTL).timestamp())}
    return jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)


def user_id_from_token(token: str, secret: str, now: datetime) -> uuid.UUID:
    if not secret:
        raise InvalidSession("JWT_SECRET is not set")
    try:
        # Expiry is checked below against the injected clock, not the wall clock.
        payload = jwt.decode(
            token,
            secret,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "sub"], "verify_exp": False},
        )
    except jwt.PyJWTError as exc:
        raise InvalidSession("token is not valid") from exc
    if payload["exp"] <= now.timestamp():
        raise InvalidSession("token has expired")
    try:
        return uuid.UUID(payload["sub"])
    except (TypeError, ValueError) as exc:
        raise InvalidSession("token subject is not a user id") from exc
