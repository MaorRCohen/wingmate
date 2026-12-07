import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from helpers import assert_error_format

QUESTION_FIELDS = {"id", "order", "text", "depth", "is_required"}
QUESTIONS_FILE = Path(__file__).resolve().parents[1] / "app" / "questions_he.json"
QUESTIONS = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
FORM_KEYS = {"m": "text_m", "f": "text_f", "p": "text_p"}


def test_questions_file_has_99_questions_in_order_with_three_forms_each():
    assert [row["order"] for row in QUESTIONS] == list(range(1, 100))
    assert len({row["source_no"] for row in QUESTIONS}) == 99
    for row in QUESTIONS:
        for key in FORM_KEYS.values():
            assert row[key].strip()


def test_questions_file_requires_only_the_first_5():
    assert [row["order"] for row in QUESTIONS if row["required"]] == [1, 2, 3, 4, 5]


def test_lists_99_questions_in_order(client: TestClient):
    response = client.get("/questions")

    assert response.status_code == 200
    questions = response.json()
    assert [question["order"] for question in questions] == list(range(1, 100))
    for question in questions:
        assert set(question) == QUESTION_FIELDS
        assert question["text"].strip()


def test_first_5_questions_are_required_and_the_rest_are_not(client: TestClient):
    questions = client.get("/questions").json()

    assert [question["is_required"] for question in questions] == [True] * 5 + [False] * 94


def test_questions_go_from_short_to_deeper(client: TestClient):
    depths = [question["depth"] for question in client.get("/questions").json()]

    assert depths[0] == "short"
    first_deeper = depths.index("deeper")
    assert all(depth == "deeper" for depth in depths[first_deeper:])
    assert set(depths) == {"short", "deeper"}


def test_questions_default_to_the_plural_or_neutral_form(client: TestClient):
    texts = [question["text"] for question in client.get("/questions").json()]

    assert texts == [row["text_p"] for row in QUESTIONS]


@pytest.mark.parametrize("form", ["m", "f", "p"])
def test_questions_come_in_the_requested_address_form(client: TestClient, form: str):
    texts = [
        question["text"] for question in client.get("/questions", params={"form": form}).json()
    ]

    assert texts == [row[FORM_KEYS[form]] for row in QUESTIONS]


@pytest.mark.parametrize("form", ["x", "M", "masculine", ""])
def test_unknown_address_form_is_a_structured_422(client: TestClient, form: str):
    response = client.get("/questions", params={"form": form})

    assert response.status_code == 422
    body = response.json()
    assert_error_format(body)
    assert body["error"]["code"] == "validation_error"
