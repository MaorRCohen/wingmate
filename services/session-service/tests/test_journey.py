"""GET /journey (the journey page's weeks) and the insight side of DELETE /history/weeks/{id}.

insight-service is a Mock here (no network). Synthetic data only; the persona is Noa.
"""

import uuid
from datetime import timedelta
from typing import Any
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.deletion import RETRY_MESSAGE
from app.insight_client import InsightJourney, InsightTask, InsightUnavailable, InsightWeek
from helpers import (
    NOA_SECOND_EMAIL,
    FakeClock,
    assert_error_format,
    send,
    signup,
    start_part,
    thread_messages,
    week_id_of_part,
)


def _insight_week(week_id: uuid.UUID, **overrides: Any) -> InsightWeek:
    fields = {
        "week_id": week_id,
        "feelings": ["sadness", "hope"],
        "topics": ["Synthetic topic from Noa's talk"],
        "task": InsightTask(text="Synthetic task: a short walk", status="open"),
    }
    fields.update(overrides)
    return InsightWeek(**fields)


def _me_id(client: TestClient) -> uuid.UUID:
    return uuid.UUID(client.get("/me").json()["id"])


def _journey_timeout(client: TestClient) -> float:
    return client.app.state.settings.insight_journey_timeout_s


def _delete_timeout(client: TestClient) -> float:
    return client.app.state.settings.delete_timeout_s


def test_each_week_comes_with_its_feelings_labels_topics_and_task(
    client: TestClient, insight: Mock, clock: FakeClock
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    clock.advance(timedelta(minutes=2))
    send(client, part_id, "Still here.")
    week_id = week_id_of_part(client, part_id)
    insight.journey.return_value = InsightJourney(weeks=[_insight_week(week_id)])

    [week] = client.get("/journey").json()

    assert week == {
        "week_id": str(week_id),
        "starts_on": "2026-12-03",
        "minutes_used": 2,
        "parts": 1,
        "feelings": [
            {"id": "sadness", "label": "עצב", "group": "hard"},
            {"id": "hope", "label": "תקווה", "group": "good"},
        ],
        "topics": ["Synthetic topic from Noa's talk"],
        "task": {"text": "Synthetic task: a short walk", "status": "open"},
    }
    insight.journey.assert_called_once_with(_me_id(client), timeout_s=_journey_timeout(client))


def test_a_week_insight_has_nothing_for_has_empty_lists_and_no_task(
    client: TestClient, insight: Mock
):
    signup(client)
    part_id = start_part(client)
    week_id = week_id_of_part(client, part_id)
    insight.journey.return_value = InsightJourney(weeks=[])

    [week] = client.get("/journey").json()

    assert (week["week_id"], week["feelings"], week["topics"], week["task"]) == (
        str(week_id),
        [],
        [],
        None,
    )


@pytest.mark.parametrize("status", ["done", "skipped"])
def test_a_done_or_skipped_task_keeps_its_status(client: TestClient, insight: Mock, status: str):
    signup(client)
    part_id = start_part(client)
    week_id = week_id_of_part(client, part_id)
    insight.journey.return_value = InsightJourney(
        weeks=[_insight_week(week_id, task=InsightTask(text="Synthetic task", status=status))]
    )

    [week] = client.get("/journey").json()

    assert week["task"] == {"text": "Synthetic task", "status": status}


def test_when_insight_is_unreachable_the_weeks_come_back_without_their_details(
    client: TestClient, insight: Mock, clock: FakeClock
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    insight.journey.side_effect = InsightUnavailable("synthetic outage")

    response = client.get("/journey")

    assert response.status_code == 200
    [week] = response.json()
    assert week["week_id"] == str(week_id_of_part(client, part_id))
    assert (week["feelings"], week["topics"], week["task"]) == (None, None, None)
    assert (week["minutes_used"], week["parts"]) == (0, 1)


def test_an_unknown_feeling_id_is_left_out_rather_than_shown(client: TestClient, insight: Mock):
    signup(client)
    part_id = start_part(client)
    week_id = week_id_of_part(client, part_id)
    insight.journey.return_value = InsightJourney(
        weeks=[_insight_week(week_id, feelings=["not_a_feeling", "joy"])]
    )

    [week] = client.get("/journey").json()

    assert [feeling["id"] for feeling in week["feelings"]] == ["joy"]


def test_a_user_sees_only_their_own_weeks_and_insight_is_asked_for_their_id_only(
    client: TestClient, app: FastAPI, insight: Mock
):
    signup(client)
    other = TestClient(app)
    signup(other, email=NOA_SECOND_EMAIL)
    other_part = start_part(other)
    other_week = week_id_of_part(other, other_part)
    insight.journey.return_value = InsightJourney(weeks=[_insight_week(other_week)])

    assert client.get("/journey").json() == []
    insight.journey.assert_called_once_with(_me_id(client), timeout_s=_journey_timeout(client))


def test_the_journey_needs_a_login(app: FastAPI):
    response = TestClient(app).get("/journey")

    assert response.status_code == 401
    assert_error_format(response.json())


def test_deleting_a_week_asks_insight_first_and_then_deletes_the_conversation(
    client: TestClient, insight: Mock
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    week_id = week_id_of_part(client, part_id)

    response = client.delete(f"/history/weeks/{week_id}")

    assert response.status_code == 204
    insight.delete_week.assert_called_once_with(
        _me_id(client), week_id, timeout_s=_delete_timeout(client)
    )
    assert thread_messages(client, part_id) == []
    assert client.get(f"/history/weeks/{week_id}").json() == {"messages": []}


def test_when_insight_fails_nothing_is_deleted_and_the_answer_is_a_503(
    client: TestClient, insight: Mock
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    send(client, part_id, "Still here.")
    week_id = week_id_of_part(client, part_id)
    insight.delete_week.side_effect = InsightUnavailable("synthetic outage")

    response = client.delete(f"/history/weeks/{week_id}")

    assert response.status_code == 503
    assert_error_format(response.json())
    assert response.json()["error"]["code"] == "service_unavailable"
    assert response.json()["error"]["message"] == RETRY_MESSAGE
    assert len(thread_messages(client, part_id)) == 4  # the conversation is still there
    [week] = client.get("/history/weeks").json()
    assert week["week_id"] == str(week_id)


def test_a_retry_after_insight_recovers_deletes_the_conversation(client: TestClient, insight: Mock):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    week_id = week_id_of_part(client, part_id)
    insight.delete_week.side_effect = [InsightUnavailable("synthetic outage"), None]

    assert client.delete(f"/history/weeks/{week_id}").status_code == 503
    assert client.delete(f"/history/weeks/{week_id}").status_code == 204

    assert thread_messages(client, part_id) == []
    assert insight.delete_week.call_count == 2


def test_another_users_week_is_404_and_insight_is_not_asked(
    client: TestClient, app: FastAPI, insight: Mock
):
    signup(client)
    other = TestClient(app)
    signup(other, email=NOA_SECOND_EMAIL)
    other_part = start_part(other)
    other_week = week_id_of_part(other, other_part)

    response = client.delete(f"/history/weeks/{other_week}")

    assert response.status_code == 404
    assert_error_format(response.json())
    insight.delete_week.assert_not_called()
