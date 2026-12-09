"""Serves the web UI's static build from session-service: one server, one origin.

The build (services/web, its dist/ folder) is copied into the image at WEB_DIST_DIR. The routes
below exist only when that folder does. They are added after every API router, so an API route
always wins. Everything else keeps the structured JSON error: a missing file, an unknown path,
or a request that is not a browser page request.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.routing import BaseRoute, Match
from starlette.types import Scope

# Files under /assets/ carry a content hash in their name, so they never change.
ASSET_CACHE = "public, max-age=31536000, immutable"
# Avatar files keep their names when they change, so a browser asks again after a day.
AVATAR_CACHE = "public, max-age=86400"
# index.html names the current hashed files, so a browser asks for it again every time.
INDEX_CACHE = "no-cache"
# Every method. A request to an unknown path then gets the JSON 404 whatever its method.
ALL_METHODS = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]


class CachedStaticFiles(StaticFiles):
    """Static files, all sent with one Cache-Control value."""

    def __init__(self, *, directory: Path, cache_control: str) -> None:
        super().__init__(directory=directory)
        self.cache_control = cache_control

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = self.cache_control
        return response


def mount_web(app: FastAPI, dist: Path) -> None:
    """Adds the web routes to app when dist exists. Call this after every API router is included."""
    if not dist.is_dir():
        return
    index = dist / "index.html"
    # The API routes as they are now. The fallback uses them to tell an API path from a page path.
    api_routes: list[BaseRoute] = list(app.router.routes)

    def index_page() -> FileResponse:
        return FileResponse(index, headers={"Cache-Control": INDEX_CACHE})

    def spa_fallback(request: Request) -> FileResponse:
        allowed = _api_methods(request, api_routes)
        if allowed:
            # A path the API knows, with another method: the same 405 the API gives.
            raise HTTPException(405, headers={"Allow": ", ".join(sorted(allowed))})
        if request.method == "GET" and "text/html" in request.headers.get("accept", ""):
            return index_page()
        raise HTTPException(404)

    app.add_api_route("/", index_page, methods=["GET"], include_in_schema=False)
    app.mount(
        "/assets",
        CachedStaticFiles(directory=dist / "assets", cache_control=ASSET_CACHE),
        name="assets",
    )
    # Vite copies services/web/public/avatars here unchanged. A build without it gets no route.
    if (dist / "avatars").is_dir():
        app.mount(
            "/avatars",
            CachedStaticFiles(directory=dist / "avatars", cache_control=AVATAR_CACHE),
            name="avatars",
        )
    app.add_api_route(
        "/{full_path:path}", spa_fallback, methods=ALL_METHODS, include_in_schema=False
    )


def _api_methods(request: Request, api_routes: list[BaseRoute]) -> set[str]:
    """The methods the API accepts for this path. Empty when no API route has this path.

    It asks each route's matches() only, so routers nested by include_router count too.
    """
    path_known = any(route.matches(request.scope)[0] is not Match.NONE for route in api_routes)
    if not path_known:
        return set()
    return {
        method
        for method in ALL_METHODS
        if any(
            route.matches({**request.scope, "method": method})[0] is Match.FULL
            for route in api_routes
        )
    }
