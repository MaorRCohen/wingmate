import pytest
from fastapi.testclient import TestClient

from app.main import SERVICE_NAME, app
from wingmate_common import create_app

ERROR_FIELDS = {"code", "message", "request_id"}


def assert_error_format(body: dict) -> None:
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) == ERROR_FIELDS
    for field in ERROR_FIELDS:
        assert isinstance(error[field], str)
        assert error[field]


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def client_with_test_routes() -> TestClient:
    test_app = create_app(SERVICE_NAME)

    @test_app.get("/items/{item_id}")
    def get_item(item_id: int) -> dict[str, int]:
        return {"id": item_id}

    @test_app.get("/boom")
    def boom() -> None:
        raise RuntimeError("synthetic failure")

    return TestClient(test_app, raise_server_exceptions=False)


def test_unknown_route_returns_structured_404(client: TestClient):
    response = client.get("/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert_error_format(body)
    assert body["error"]["code"] == "not_found"
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]


def test_wrong_method_returns_structured_405(client: TestClient):
    response = client.post("/health")

    assert response.status_code == 405
    body = response.json()
    assert_error_format(body)
    assert body["error"]["code"] == "method_not_allowed"


def test_request_id_from_header_is_reused(client: TestClient):
    response = client.get("/does-not-exist", headers={"X-Request-ID": "noa-req-1"})

    assert response.json()["error"]["request_id"] == "noa-req-1"
    assert response.headers["X-Request-ID"] == "noa-req-1"


def test_validation_error_returns_structured_422(client_with_test_routes: TestClient):
    response = client_with_test_routes.get("/items/not-a-number")

    assert response.status_code == 422
    body = response.json()
    assert_error_format(body)
    assert body["error"]["code"] == "validation_error"
    assert "item_id" in body["error"]["message"]


def test_unhandled_exception_returns_structured_500(client_with_test_routes: TestClient):
    response = client_with_test_routes.get("/boom")

    assert response.status_code == 500
    body = response.json()
    assert_error_format(body)
    assert body["error"]["code"] == "internal_error"
    assert body["error"]["message"] == "Internal server error"
