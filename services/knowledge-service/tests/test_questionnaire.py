import json
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from helpers import NOA_TEXT, assert_error_format, post_answer, question_ids

QUESTIONS = json.loads(
    (Path(__file__).resolve().parents[1] / "app" / "questions_he.json").read_text(encoding="utf-8")
)


def get_questionnaire(client: TestClient, user_id: str = "noa", form: str | None = None) -> dict:
    params = {} if form is None else {"form": form}
    response = client.get(f"/users/{user_id}/questionnaire", params=params)
    assert response.status_code == 200
    return response.json()


def test_new_user_starts_at_the_first_question_and_cannot_skip(client: TestClient):
    body = get_questionnaire(client)

    assert body["answered_count"] == 0
    assert body["next_question"]["order"] == 1
    assert body["can_skip"] is False


def test_can_skip_becomes_true_after_5_required_answers(client: TestClient):
    ids = question_ids(client)
    for question_id in ids[:4]:
        post_answer(client, "noa", question_id)

    body = get_questionnaire(client)
    assert body["answered_count"] == 4
    assert body["can_skip"] is False

    post_answer(client, "noa", ids[4])

    body = get_questionnaire(client)
    assert body["answered_count"] == 5
    assert body["can_skip"] is True
    assert body["next_question"]["order"] == 6


def test_user_can_keep_going_after_the_skip_point(client: TestClient):
    ids = question_ids(client)
    for question_id in ids[:6]:
        post_answer(client, "noa", question_id)

    body = get_questionnaire(client)
    assert body["answered_count"] == 6
    assert body["can_skip"] is True
    assert body["next_question"]["order"] == 7


def test_optional_questions_alone_do_not_unlock_skip(client: TestClient):
    ids = question_ids(client)
    for question_id in ids[5:10]:
        post_answer(client, "noa", question_id)

    body = get_questionnaire(client)
    assert body["answered_count"] == 5
    assert body["can_skip"] is False


def test_the_five_required_questions_can_be_answered_in_any_order(client: TestClient):
    # Answering is not a sequence: each answer is stored by its question id. The status then counts
    # the five required answers wherever they came from, and the next question is still the first
    # one not yet answered, in order.
    ids = question_ids(client)
    shuffled = [ids[3], ids[0], ids[4], ids[1], ids[2]]
    for question_id in shuffled:
        assert post_answer(client, "noa", question_id).status_code == 201

    body = get_questionnaire(client)
    assert body["answered_count"] == 5
    assert body["can_skip"] is True
    assert body["next_question"]["order"] == 6
    assert [answer["question_id"] for answer in body["answers"]] == ids[:5]


def test_no_next_question_after_all_99_are_answered(client: TestClient):
    for question_id in question_ids(client):
        post_answer(client, "noa", question_id)

    body = get_questionnaire(client)
    assert body["answered_count"] == 99
    assert body["next_question"] is None
    assert body["can_skip"] is True


def test_unknown_user_gets_an_empty_questionnaire_not_404(client: TestClient):
    body = get_questionnaire(client, user_id="nobody-yet")

    assert body["answered_count"] == 0
    assert body["next_question"]["order"] == 1
    assert body["can_skip"] is False


def test_questionnaire_lists_the_users_answers_in_question_order_with_their_findings(
    client: TestClient,
):
    ids = question_ids(client)
    post_answer(client, "noa", ids[1])
    post_answer(client, "noa", ids[0])
    questions = {question["id"]: question["text"] for question in client.get("/questions").json()}

    answers = get_questionnaire(client)["answers"]

    assert [answer["question_id"] for answer in answers] == ids[:2]
    first = answers[0]
    assert set(first) == {"id", "question_id", "question_text", "text", "answered_at", "findings"}
    assert first["question_text"] == questions[ids[0]]
    assert first["text"] == NOA_TEXT
    assert len(first["findings"]) == 3
    assert set(first["findings"][0]) == {
        "research_doc_id",
        "title",
        "publisher",
        "url",
        "evidence_level",
        "finding",
    }


def test_each_answer_says_when_it_was_saved(client: TestClient):
    ids = question_ids(client)
    saved = post_answer(client, "noa", ids[0]).json()

    [answer] = get_questionnaire(client)["answers"]

    assert answer["answered_at"] == saved["answered_at"]
    assert datetime.fromisoformat(answer["answered_at"]).tzinfo is not None  # carries its offset


def test_a_new_user_has_no_answers(client: TestClient):
    assert get_questionnaire(client)["answers"] == []


def test_questionnaire_answers_show_only_that_users_answers(client: TestClient):
    post_answer(client, "someone-else", question_ids(client)[0])

    assert get_questionnaire(client)["answers"] == []


def test_questionnaire_defaults_to_the_plural_or_neutral_form(client: TestClient):
    body = get_questionnaire(client)

    assert body["next_question"]["text"] == QUESTIONS[0]["text_p"]


@pytest.mark.parametrize(("form", "key"), [("m", "text_m"), ("f", "text_f"), ("p", "text_p")])
def test_next_question_and_answered_questions_use_the_requested_form(
    client: TestClient, form: str, key: str
):
    post_answer(client, "noa", question_ids(client)[0])

    body = get_questionnaire(client, form=form)

    assert body["next_question"]["text"] == QUESTIONS[1][key]
    assert body["answers"][0]["question_text"] == QUESTIONS[0][key]
    assert body["answers"][0]["text"] == NOA_TEXT  # the user's own words are never changed


def test_unknown_address_form_on_the_questionnaire_is_a_structured_422(client: TestClient):
    response = client.get("/users/noa/questionnaire", params={"form": "x"})

    assert response.status_code == 422
    body = response.json()
    assert_error_format(body)
    assert body["error"]["code"] == "validation_error"
