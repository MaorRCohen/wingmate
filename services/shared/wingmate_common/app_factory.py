"""App factory: every Wingmate service is built the same way."""

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager

from fastapi import FastAPI

from .errors import register_error_handlers


def create_app(
    service_name: str,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None,
) -> FastAPI:
    app = FastAPI(title=service_name, version="0.1.0", lifespan=lifespan)
    register_error_handlers(app)

    @app.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        return {"status": "ok", "service": service_name}

    return app
