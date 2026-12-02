from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import Answer, AnswerFinding
from helpers import post_answer, question_ids


def test_delete_removes_all_answers_and_findings_of_that_user(client: TestClient, db: Session):
    ids = question_ids(client)
    post_answer(client, "noa", ids[0])
    post_answer(client, "noa", ids[1])
    post_answer(client, "other-user", ids[0])

    response = client.delete("/users/noa")

    assert response.status_code == 204
    assert response.content == b""
    remaining_answers = db.scalars(select(Answer)).all()
    assert [answer.user_id for answer in remaining_answers] == ["other-user"]
    remaining_findings = db.scalar(select(func.count()).select_from(AnswerFinding))
    assert remaining_findings == 3  # only other-user's three findings are left
    assert client.get("/users/noa/questionnaire").json()["answered_count"] == 0


def test_deleting_a_user_without_answers_is_a_no_op(client: TestClient):
    response = client.delete("/users/nobody-yet")

    assert response.status_code == 204
