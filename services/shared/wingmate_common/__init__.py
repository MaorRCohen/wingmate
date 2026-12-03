"""Shared code for the Wingmate services: app factory and structured errors."""

from .app_factory import create_app
from .errors import error_response, register_error_handlers
from .internal import create_internal_router, internal_headers

__all__ = [
    "create_app",
    "create_internal_router",
    "error_response",
    "internal_headers",
    "register_error_handlers",
]
