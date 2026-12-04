from fastapi.testclient import TestClient

from helpers import NOA_TEXT, post_answer, question_ids


def get_questionnaire(client: TestClient, user_id: str = "noa") -> dict:
    response = client.get(f"/users/{user_id}/questionnaire")
    assert response.status_code == 200
    return response.json()


def test_new_user_starts_at_the_first_question_and_cannot_skip(client: TestClient):
    body = get_questionnaire(client)

    assert body["answered_count"] == 0
    assert body["next_question"]["order"] == 1
    assert body["can_skip"] is False


def test_can_skip_becomes_true_after_10_required_answers(client: TestClient):
    ids = question_ids(client)
    for question_id in ids[:9]:
        post_answer(client, "noa", question_id)

    body = get_questionnaire(client)
    assert body["answered_count"] == 9
    assert body["can_skip"] is False

    post_answer(client, "noa", ids[9])

    body = get_questionnaire(client)
    assert body["answered_count"] == 10
    assert body["can_skip"] is True
    assert body["next_question"]["order"] == 11


def test_user_can_keep_going_after_the_skip_point(client: TestClient):
    ids = question_ids(client)
    for question_id in ids[:11]:
        post_answer(client, "noa", question_id)

    body = get_questionnaire(client)
    assert body["answered_count"] == 11
    assert body["can_skip"] is True
    assert body["next_question"]["order"] == 12


def test_optional_questions_alone_do_not_unlock_skip(client: TestClient):
    ids = question_ids(client)
    for question_id in ids[10:]:
        post_answer(client, "noa", question_id)

    body = get_questionnaire(client)
    assert body["answered_count"] == 5
    assert body["can_skip"] is False


def test_no_next_question_after_all_15_are_answered(client: TestClient):
    for question_id in question_ids(client):
        post_answer(client, "noa", question_id)

    body = get_questionnaire(client)
    assert body["answered_count"] == 15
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
    assert set(first) == {"id", "question_id", "question_text", "text", "findings"}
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


def test_a_new_user_has_no_answers(client: TestClient):
    assert get_questionnaire(client)["answers"] == []


def test_questionnaire_answers_show_only_that_users_answers(client: TestClient):
    post_answer(client, "someone-else", question_ids(client)[0])

    assert get_questionnaire(client)["answers"] == []
