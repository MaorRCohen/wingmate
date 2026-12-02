"""Small request helpers shared by the test modules (synthetic persona "Noa" only)."""

from __future__ import annotations

from fastapi.testclient import TestClient

NOA_TEXT = "I moved to a new city last month and I do not know anyone here yet."
ERROR_FIELDS = {"code", "message", "request_id"}


def post_answer(client: TestClient, user_id: str, question_id: int, text: str = NOA_TEXT):
    return client.post(
        "/answers", json={"user_id": user_id, "question_id": question_id, "text": text}
    )


def question_ids(client: TestClient) -> list[int]:
    """Question ids in questionnaire order (order 1 first)."""
    return [question["id"] for question in client.get("/questions").json()]


def assert_error_format(body: dict) -> None:
    assert set(body) == {"error"}
    assert set(body["error"]) == ERROR_FIELDS
    assert all(
        isinstance(body["error"][field], str) and body["error"][field] for field in ERROR_FIELDS
    )
