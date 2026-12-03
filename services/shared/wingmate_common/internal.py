"""Internal API: routes that only other Wingmate services call, guarded by a shared token.

The token comes from INTERNAL_TOKEN and travels in the X-Internal-Token header.
- Unset or empty INTERNAL_TOKEN on the server: every /internal request is refused (fail closed).
- Missing or wrong token: 404, the same answer as an unknown route.
- The routes are left out of the OpenAPI schema (/docs, /openapi.json).
The check runs once for the whole router, as a router-level dependency.
"""

from __future__ import annotations

import logging
import os
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request

logger = logging.getLogger(__name__)

INTERNAL_TOKEN_ENV = "INTERNAL_TOKEN"
INTERNAL_TOKEN_HEADER = "X-Internal-Token"


def _expected_token() -> str:
    return os.environ.get(INTERNAL_TOKEN_ENV, "")


def require_internal_token(request: Request) -> None:
    expected = _expected_token()
    if not expected:
        logger.warning("%s is not set: refusing /internal request", INTERNAL_TOKEN_ENV)
        raise HTTPException(status_code=404)
    provided = request.headers.get(INTERNAL_TOKEN_HEADER, "")
    if not secrets.compare_digest(provided.encode(), expected.encode()):
        raise HTTPException(status_code=404)


def create_internal_router() -> APIRouter:
    return APIRouter(
        prefix="/internal",
        include_in_schema=False,
        dependencies=[Depends(require_internal_token)],
    )


def internal_headers() -> dict[str, str]:
    """Headers for an outgoing httpx call to another service's /internal API."""
    token = _expected_token()
    if not token:
        raise RuntimeError(f"{INTERNAL_TOKEN_ENV} is not set: cannot call another service")
    return {INTERNAL_TOKEN_HEADER: token}
