"""Shared code for the Wingmate services: app factory and structured errors."""

from .app_factory import create_app
from .errors import error_response, register_error_handlers

__all__ = ["create_app", "error_response", "register_error_handlers"]
