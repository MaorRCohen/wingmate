"""The progress email in session-service: eligibility, the request, its consent, and the address
insight-service may read for it. insight-service is a mock here; the database is real. Synthetic
data (persona Noa)."""

from datetime import timedelta
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import Part, User, Week
from app.insight_client import InsightUnavailable
from app.progress import TALK_WEEKS_PER_EMAIL, progress_status
from helpers import (
    NOA_EMAIL,
    NOW,
    TEST_INTERNAL_TOKEN,
    FakeClock,
    assert_error_format,
    signup,
)

PROGRESS = "/me/progress-email"
WEEKS_WITH_TALKS = "weeks_with_talks"
WEEKS_NEEDED = "weeks_needed"
ELIGIBLE = "eligible"


@pytest.fixture(autouse=True)
def server_token(internal: dict[str, str]) -> None:
    """Sets INTERNAL_TOKEN on the server, the side the internal calls below are checked against."""


def noa_id(db: Session) -> object:
    return db.scalar(select(User.id).where(User.email == NOA_EMAIL))


def talk_week(db: Session, user_id, starts_on, last_activity) -> None:
    """A week with one talk whose last message is at last_activity (None: no message was sent)."""
    week = Week(user_id=user_id, starts_on=starts_on, seconds_used=0)
    db.add(week)
    db.flush()
    db.add(
        Part(
            week_id=week.id,
            langgraph_thread_id=f"synthetic-{week.id}",
            started_at=last_activity or NOW,
            last_activity_at=last_activity,
            status="paused",
        )
    )
    db.commit()


def add_talk_weeks(db: Session, user_id, count: int, start: int = 0) -> None:
    for index in range(start, start + count):
        when = NOW - timedelta(days=7 * (20 - index))
        talk_week(db, user_id, when.date(), when)


def internal_address(client: TestClient, user_id, purpose: str):
    return client.get(
        f"/internal/users/{user_id}/email",
        params={"purpose": purpose},
        headers={"X-Internal-Token": TEST_INTERNAL_TOKEN},
    )


# ---- the rule, on its own (no database) ----------------------------------------------------------


def test_the_first_email_needs_four_talk_weeks():
    assert progress_status(3, None).eligible is False
    assert progress_status(4, None).eligible is True


def test_the_next_email_needs_four_more_than_the_count_when_the_last_was_asked_for():
    status = progress_status(6, 4)

    assert status.eligible is False
    assert status.weeks_needed == 2


def test_the_weeks_still_needed_are_zero_when_eligible_and_never_negative():
    assert progress_status(12, 4).weeks_needed == 0
    assert progress_status(4, None).weeks_needed == 0


def test_the_constant_is_four_talk_weeks():
    assert TALK_WEEKS_PER_EMAIL == 4


# ---- the endpoints ----------------------------------------------------------------------------


def test_a_new_account_has_no_talk_weeks_and_is_not_eligible(client: TestClient):
    signup(client)

    body = client.get(PROGRESS).json()

    assert body == {ELIGIBLE: False, WEEKS_WITH_TALKS: 0, WEEKS_NEEDED: 4}


def test_four_talk_weeks_make_it_eligible(client: TestClient, db: Session):
    signup(client)
    add_talk_weeks(db, noa_id(db), 4)

    body = client.get(PROGRESS).json()

    assert body[ELIGIBLE] is True
    assert body[WEEKS_WITH_TALKS] == 4
    assert body[WEEKS_NEEDED] == 0


def test_a_week_with_no_message_is_not_a_talk_week(client: TestClient, db: Session):
    signup(client)
    user_id = noa_id(db)
    add_talk_weeks(db, user_id, 3)
    talk_week(db, user_id, (NOW - timedelta(days=2)).date(), None)

    assert client.get(PROGRESS).json()[WEEKS_WITH_TALKS] == 3


def test_a_message_after_now_does_not_count_yet(client: TestClient, db: Session):
    signup(client)
    user_id = noa_id(db)
    add_talk_weeks(db, user_id, 3)
    talk_week(db, user_id, (NOW + timedelta(days=1)).date(), NOW + timedelta(hours=1))

    assert client.get(PROGRESS).json()[WEEKS_WITH_TALKS] == 3


def test_asking_before_four_talk_weeks_is_a_409_and_nothing_is_sent(
    client: TestClient, db: Session, insight: Mock
):
    signup(client)
    add_talk_weeks(db, noa_id(db), 3)

    response = client.post(PROGRESS)

    assert response.status_code == 409
    assert_error_format(response.json())
    insight.progress_email.assert_not_called()
    assert db.scalar(select(User.progress_email_consent_at).where(User.email == NOA_EMAIL)) is None


def test_asking_with_four_talk_weeks_stores_the_consent_and_asks_insight(
    client: TestClient, db: Session, insight: Mock, clock: FakeClock
):
    signup(client)
    user_id = noa_id(db)
    add_talk_weeks(db, user_id, 4)

    response = client.post(PROGRESS)

    assert response.status_code == 202
    insight.progress_email.assert_called_once()
    assert insight.progress_email.call_args.args[0] == user_id
    stored = db.scalar(select(User.progress_email_consent_at).where(User.email == NOA_EMAIL))
    assert stored is not None


def test_the_next_request_waits_for_four_more_talk_weeks(
    client: TestClient, db: Session, insight: Mock
):
    signup(client)
    user_id = noa_id(db)
    add_talk_weeks(db, user_id, 4)
    assert client.post(PROGRESS).status_code == 202

    assert client.post(PROGRESS).status_code == 409
    assert client.get(PROGRESS).json()[WEEKS_NEEDED] == 4


def test_four_more_talk_weeks_after_the_request_make_it_eligible_again(
    client: TestClient, db: Session, insight: Mock, clock: FakeClock
):
    signup(client)
    user_id = noa_id(db)
    add_talk_weeks(db, user_id, 4)
    client.post(PROGRESS)  # the mark: four talk weeks at NOW
    clock.advance(timedelta(days=1))  # within the cookie's seven days
    for index in range(4):  # four more talk weeks, all after the request
        activity = NOW + timedelta(hours=index + 1)
        talk_week(db, user_id, (NOW + timedelta(days=index)).date(), activity)

    assert client.get(PROGRESS).json()[ELIGIBLE] is True


def test_insight_unavailable_gives_a_503_and_puts_the_consent_back(
    client: TestClient, db: Session, insight: Mock
):
    signup(client)
    add_talk_weeks(db, noa_id(db), 4)
    insight.progress_email.side_effect = InsightUnavailable("down")

    response = client.post(PROGRESS)

    assert response.status_code == 503
    assert_error_format(response.json())
    assert db.scalar(select(User.progress_email_consent_at).where(User.email == NOA_EMAIL)) is None


def test_after_a_503_the_same_request_can_be_made_again(
    client: TestClient, db: Session, insight: Mock
):
    signup(client)
    add_talk_weeks(db, noa_id(db), 4)
    insight.progress_email.side_effect = InsightUnavailable("down")
    client.post(PROGRESS)
    insight.progress_email.side_effect = None

    assert client.post(PROGRESS).status_code == 202


def test_the_endpoints_need_a_signed_in_user(client: TestClient):
    assert client.get(PROGRESS).status_code == 401
    response = client.post(PROGRESS)
    assert response.status_code == 401
    assert_error_format(response.json())


def test_the_address_is_given_to_insight_only_after_the_request(
    client: TestClient, db: Session, insight: Mock
):
    signup(client)
    user_id = noa_id(db)
    assert internal_address(client, user_id, "progress").status_code == 404

    add_talk_weeks(db, user_id, 4)
    client.post(PROGRESS)

    body = internal_address(client, user_id, "progress").json()
    assert body == {"email": NOA_EMAIL}


def test_the_reminder_address_is_unchanged_by_the_progress_request(
    client: TestClient, db: Session, insight: Mock
):
    signup(client)  # reminders are off
    user_id = noa_id(db)
    add_talk_weeks(db, user_id, 4)
    client.post(PROGRESS)

    assert internal_address(client, user_id, "reminder").status_code == 404


def test_a_progress_address_is_a_404_for_an_unknown_user(client: TestClient):
    import uuid

    response = internal_address(client, uuid.uuid4(), "progress")

    assert response.status_code == 404


def test_two_talks_in_one_week_count_as_one_talk_week(client: TestClient, db: Session):
    signup(client)
    user_id = noa_id(db)
    when = NOW - timedelta(days=3)
    week = Week(user_id=user_id, starts_on=when.date(), seconds_used=0)
    db.add(week)
    db.flush()
    for hours in (0, 2):
        db.add(
            Part(
                week_id=week.id,
                langgraph_thread_id=f"synthetic-{hours}-{week.id}",
                started_at=when,
                last_activity_at=when + timedelta(hours=hours),
                status="paused",
            )
        )
    db.commit()

    assert client.get(PROGRESS).json()[WEEKS_WITH_TALKS] == 1
