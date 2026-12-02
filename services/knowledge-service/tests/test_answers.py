import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import Answer, AnswerFinding
from helpers import NOA_TEXT, assert_error_format, post_answer, question_ids


def test_post_answer_saves_it_with_three_research_findings(
    client: TestClient, embedder, db: Session
):
    response = post_answer(client, "noa", question_ids(client)[0])

    assert response.status_code == 201
    body = response.json()
    assert body["user_id"] == "noa"
    assert body["text"] == NOA_TEXT
    assert body["answered_at"]
    assert len(body["findings"]) == 3
    for finding in body["findings"]:
        assert {"research_doc_id", "title", "publisher", "evidence_level", "url", "finding"} <= set(
            finding
        )
        assert finding["finding"]
    assert NOA_TEXT in embedder.calls  # the answer is embedded to search the library

    answers = db.scalars(select(Answer).where(Answer.user_id == "noa")).all()
    assert len(answers) == 1
    stored_findings = db.scalar(
        select(func.count())
        .select_from(AnswerFinding)
        .where(AnswerFinding.answer_id == answers[0].id)
    )
    assert stored_findings == 3


def test_findings_are_the_top_3_research_chunks_for_the_answer(
    client: TestClient, add_research_doc
):
    unrelated_id = add_research_doc(
        title="Synthetic unrelated chunk", chunk_text="volcano lava geology eruption"
    )

    findings = post_answer(client, "noa", question_ids(client)[0]).json()["findings"]
    search = client.post("/research/search", json={"query": NOA_TEXT, "k": 3}).json()

    assert [finding["research_doc_id"] for finding in findings] == [chunk["id"] for chunk in search]
    assert unrelated_id not in [finding["research_doc_id"] for finding in findings]


def test_answer_to_unknown_question_returns_404_and_saves_nothing(client: TestClient, db: Session):
    response = post_answer(client, "noa", 999)

    assert response.status_code == 404
    body = response.json()
    assert_error_format(body)
    assert body["error"]["code"] == "not_found"
    assert db.scalar(select(func.count()).select_from(Answer)) == 0


@pytest.mark.parametrize(
    "payload",
    [
        {"user_id": "noa", "question_id": 1},
        {"user_id": "noa", "question_id": 1, "text": "   "},
        {"user_id": "", "question_id": 1, "text": NOA_TEXT},
        {"user_id": "noa", "question_id": "one", "text": NOA_TEXT},
        {"user_id": "noa", "question_id": 0, "text": NOA_TEXT},
        {"user_id": "noa", "question_id": 1, "text": "x" * 2001},
    ],
    ids=[
        "missing-text",
        "blank-text",
        "empty-user-id",
        "question-id-not-int",
        "question-id-zero",
        "text-too-long",
    ],
)
def test_invalid_answer_returns_structured_422(client: TestClient, payload: dict):
    response = client.post("/answers", json=payload)

    assert response.status_code == 422
    body = response.json()
    assert_error_format(body)
    assert body["error"]["code"] == "validation_error"


def test_answering_again_replaces_the_previous_answer(client: TestClient, db: Session):
    question_id = question_ids(client)[0]
    post_answer(client, "noa", question_id, text=NOA_TEXT)

    response = post_answer(client, "noa", question_id, text="Now I have two friends here.")

    assert response.status_code == 201
    answers = db.scalars(select(Answer).where(Answer.user_id == "noa")).all()
    assert len(answers) == 1
    assert answers[0].text == "Now I have two friends here."
    assert db.scalar(select(func.count()).select_from(AnswerFinding)) == 3
