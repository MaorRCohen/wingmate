"""The web UI's static build, served by session-service from WEB_DIST_DIR (app/web.py).

The build here is a fake one in tmp_path: no Vite, no network.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from wingmate_common import create_app

from app.settings import Settings
from app.web import mount_web
from helpers import ERROR_FIELDS, TEST_JWT_SECRET

INDEX_HTML = '<!doctype html><html lang="he" dir="rtl"><title>Wingmate</title></html>'
ASSET_JS = "console.log('wingmate');"
ASSET_CACHE = "public, max-age=31536000, immutable"
AVATAR_CACHE = "public, max-age=86400"
AVATAR_BYTES = b"synthetic avatar bytes, not a real image"
# What a browser sends when it loads a page.
PAGE_ACCEPT = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
JSON_ACCEPT = {"Accept": "application/json"}


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    folder = tmp_path / "dist"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text(INDEX_HTML, encoding="utf-8")
    (folder / "assets" / "app-abc123.js").write_text(ASSET_JS, encoding="utf-8")
    return folder


@pytest.fixture
def avatars(dist: Path) -> Path:
    # Requested before client: the folder must exist when the app is built, as it is at deploy.
    folder = dist / "avatars"
    (folder / "posters").mkdir(parents=True)
    (folder / "posters" / "dog.webp").write_bytes(AVATAR_BYTES)
    (folder / "dog.glb").write_bytes(AVATAR_BYTES)
    return folder


@pytest.fixture
def settings(dist: Path) -> Settings:
    # Replaces conftest's settings for this module: the same, plus the fake build folder.
    return Settings(
        jwt_secret=TEST_JWT_SECRET,
        cookie_secure=False,
        guardrail_id="",
        guardrail_version="",
        web_dist_dir=str(dist),
    )


def test_root_serves_index_html_and_is_never_cached(client: TestClient):
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["cache-control"] == "no-cache"
    assert response.text == INDEX_HTML


def test_assets_are_served_with_a_one_year_immutable_cache(client: TestClient):
    response = client.get("/assets/app-abc123.js")

    assert response.status_code == 200
    assert response.headers["cache-control"] == ASSET_CACHE
    assert response.text == ASSET_JS


def test_avatar_posters_are_served_with_a_one_day_cache(avatars: Path, client: TestClient):
    response = client.get("/avatars/posters/dog.webp")

    assert response.status_code == 200
    assert response.headers["cache-control"] == AVATAR_CACHE
    assert response.content == AVATAR_BYTES


def test_avatar_models_are_served_with_a_one_day_cache(avatars: Path, client: TestClient):
    response = client.get("/avatars/dog.glb")

    assert response.status_code == 200
    assert response.headers["cache-control"] == AVATAR_CACHE
    assert response.content == AVATAR_BYTES


def test_a_missing_avatar_is_a_json_404_even_for_a_browser(avatars: Path, client: TestClient):
    response = client.get("/avatars/missing.glb", headers=PAGE_ACCEPT)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_a_page_path_for_a_browser_gets_index_html(client: TestClient):
    response = client.get("/app/journey", headers=PAGE_ACCEPT)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["cache-control"] == "no-cache"
    assert response.text == INDEX_HTML


def test_an_unknown_path_for_json_keeps_the_structured_404(client: TestClient):
    response = client.get("/no-such-route", headers=JSON_ACCEPT)

    assert response.status_code == 404
    body = response.json()
    assert set(body["error"]) == ERROR_FIELDS
    assert body["error"]["code"] == "not_found"
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]


def test_a_missing_asset_is_a_json_404_even_for_a_browser(client: TestClient):
    response = client.get("/assets/missing-999.js", headers=PAGE_ACCEPT)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_a_post_to_an_unknown_path_is_a_json_404_not_a_page(client: TestClient):
    response = client.post("/no-such-route", headers=PAGE_ACCEPT)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_api_paths_win_over_the_page(client: TestClient):
    public = client.get("/terms", headers=PAGE_ACCEPT)
    signed_in_only = client.get("/me", headers=PAGE_ACCEPT)

    assert public.status_code == 200
    assert "version" in public.json()
    assert signed_in_only.status_code == 401
    assert signed_in_only.json()["error"]["code"] == "unauthorized"


def test_a_known_api_path_with_another_method_is_still_405(client: TestClient):
    response = client.get("/chat", headers=PAGE_ACCEPT)  # /chat is POST only

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
    assert "POST" in response.headers["allow"]


def test_health_is_unchanged(client: TestClient):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "session-service"}


def test_without_a_build_folder_no_web_route_is_added(tmp_path: Path):
    app = create_app("test")
    routes_before = len(app.router.routes)

    mount_web(app, tmp_path / "missing")

    assert len(app.router.routes) == routes_before
    response = TestClient(app).get("/", headers=PAGE_ACCEPT)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_mount_web_adds_the_web_routes_after_the_api(dist: Path):
    app = FastAPI()
    routes_before = len(app.router.routes)

    mount_web(app, dist)

    assert len(app.router.routes) == routes_before + 3  # "/", "/assets", the fallback
    assert app.router.routes[-1].path == "/{full_path:path}"
