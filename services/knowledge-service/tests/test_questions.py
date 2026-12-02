from fastapi.testclient import TestClient

QUESTION_FIELDS = {"id", "order", "text", "depth", "is_required"}


def test_lists_15_questions_in_order(client: TestClient):
    response = client.get("/questions")

    assert response.status_code == 200
    questions = response.json()
    assert [question["order"] for question in questions] == list(range(1, 16))
    for question in questions:
        assert set(question) == QUESTION_FIELDS
        assert question["text"].strip()


def test_first_10_questions_are_required(client: TestClient):
    questions = client.get("/questions").json()

    assert [question["is_required"] for question in questions] == [True] * 10 + [False] * 5


def test_questions_go_from_short_to_deeper(client: TestClient):
    depths = [question["depth"] for question in client.get("/questions").json()]

    assert depths[0] == "short"
    first_deeper = depths.index("deeper")
    assert all(depth == "deeper" for depth in depths[first_deeper:])
    assert set(depths) == {"short", "deeper"}
