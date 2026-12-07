"""The task report: when the person clearly says how the open task went, insight-service hears it
(best effort), with their own words. Synthetic data only (persona "Noa").
"""

from typing import Any
from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.insight_client import InsightUnavailable
from app.safety.classifier import Level
from fakes import FakeChatModel, FakeClassifier
from helpers import part_row, send, signup, start_part

TASK = "Synthetic task: a short walk on Friday"
REPORT_WORDS = "Synthetic: I did it on Friday, it helped."


def open_task(week_id: str = "00000000-0000-4000-8000-00000000b001") -> dict[str, Any]:
    return {
        "part": {"topics": "Synthetic topic", "feelings": []},
        "task": {"week_id": week_id, "text": TASK},
    }


def test_a_clear_report_is_sent_with_the_users_words(
    client: TestClient, insight: Mock, llm: FakeChatModel
):
    insight.latest.return_value = open_task()
    llm.drafts = [{"text": "Synthetic reply.", "task_report": "done"}]
    signup(client)
    part_id = start_part(client)

    response = send(client, part_id, REPORT_WORDS)

    assert response.status_code == 200
    insight.report_task.assert_called_once_with(
        week_id=part_row(client, part_id).week_id,
        status="done",
        user_report=REPORT_WORDS,
    )


def test_a_skipped_task_is_reported_as_skipped(
    client: TestClient, insight: Mock, llm: FakeChatModel
):
    insight.latest.return_value = open_task()
    llm.drafts = [{"text": "Synthetic reply.", "task_report": "skipped"}]
    signup(client)
    part_id = start_part(client)

    send(client, part_id, "Synthetic: I did not get to it.")

    assert insight.report_task.call_args.kwargs["status"] == "skipped"


def test_no_report_without_an_open_task(client: TestClient, insight: Mock, llm: FakeChatModel):
    insight.latest.return_value = None  # no task is open for the week
    llm.drafts = [{"text": "Synthetic reply.", "task_report": "done"}]
    signup(client)
    part_id = start_part(client)

    send(client, part_id, "Synthetic message.")

    insight.report_task.assert_not_called()


def test_no_report_when_the_reply_does_not_report(
    client: TestClient, insight: Mock, llm: FakeChatModel
):
    insight.latest.return_value = open_task()
    signup(client)
    part_id = start_part(client)

    send(client, part_id, "Synthetic message without a report.")

    insight.report_task.assert_not_called()


def test_a_stop_reports_nothing(client: TestClient, insight: Mock, classifier: FakeClassifier):
    insight.latest.return_value = open_task()
    classifier.answer(Level.CURRENT)
    signup(client)
    part_id = start_part(client)

    send(client, part_id, "Synthetic message that stops the talk.")

    insight.report_task.assert_not_called()


def test_a_failed_report_still_answers_the_chat(
    client: TestClient, insight: Mock, llm: FakeChatModel
):
    insight.latest.return_value = open_task()
    insight.report_task.side_effect = InsightUnavailable("synthetic outage")
    llm.drafts = [{"text": "Synthetic reply.", "task_report": "done"}]
    signup(client)
    part_id = start_part(client)

    response = send(client, part_id, REPORT_WORDS)

    assert response.status_code == 200
    assert response.json()["text"] == "Synthetic reply."


def test_a_report_is_sent_once_and_not_again_on_the_next_message(
    client: TestClient, insight: Mock, llm: FakeChatModel
):
    insight.latest.return_value = open_task()
    llm.drafts = [{"text": "Synthetic reply.", "task_report": "done"}]
    signup(client)
    part_id = start_part(client)
    send(client, part_id, REPORT_WORDS)

    send(client, part_id, "Synthetic next message, no report.")

    assert insight.report_task.call_count == 1
