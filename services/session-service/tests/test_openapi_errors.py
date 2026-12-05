"""Swagger documents every status a route can return, with the shared error body."""

import pytest
from fastapi.testclient import TestClient

from app.main import app

ERROR_BODY = {"$ref": "#/components/schemas/ErrorResponse"}


@pytest.fixture(scope="module")
def spec() -> dict:
    return TestClient(app).get("/openapi.json").json()


@pytest.mark.parametrize(
    ("path", "method", "codes"),
    [
        ("/parts/{part_id}/pause", "post", {"401", "404", "409", "422"}),
        ("/safety/check-in", "post", {"401", "404", "409", "422"}),
        ("/chat", "post", {"401", "404", "409", "422", "503"}),
        ("/history/weeks/{week_id}", "get", {"401", "404", "422"}),
        ("/me", "delete", {"401", "422", "503"}),
        ("/memories/{key}", "delete", {"401", "404", "409", "422", "503"}),
    ],
)
def test_each_status_a_route_can_raise_is_documented_as_the_error_body(
    spec: dict, path: str, method: str, codes: set[str]
):
    responses = spec["paths"][path][method]["responses"]

    assert codes <= set(responses)
    for code in codes:
        assert responses[code]["content"]["application/json"]["schema"] == ERROR_BODY
