from fastapi.testclient import TestClient

from app.main import app


def test_health_returns_ok_with_service_name():
    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "knowledge-service"}
