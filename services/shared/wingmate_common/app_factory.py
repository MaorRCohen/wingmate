"""App factory: every Wingmate service is built the same way."""

from fastapi import FastAPI

from .errors import register_error_handlers


def create_app(service_name: str) -> FastAPI:
    app = FastAPI(title=service_name, version="0.1.0")
    register_error_handlers(app)

    @app.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        return {"status": "ok", "service": service_name}

    return app
