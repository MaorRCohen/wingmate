"""The reminder box at signup, the settings switch, and what insight-service may read about it.
Synthetic data only ("Noa").

Reminder emails are off unless the person turns them on: by the box at signup, or by the settings
switch. Accepting the Terms never turns them on. The address leaves session only through
/internal/users/{id}/email, and only for purpose "reminder" and a user who turned reminders on.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import User, Week
from helpers import (
    NOA_EMAIL,
    NOA_SECOND_EMAIL,
    NOW,
    TEST_INTERNAL_TOKEN,
    FakeClock,
    assert_error_format,
    begin_deleting,
    part_row,
    send,
    sign_in,
    signup,
    start_part,
)

CANDIDATES = "/internal/reminder-candidates"
PREFERENCES = "/me/email-preferences"
ONE_WEEK = timedelta(days=7)
NEXT_RESET = datetime(2026, 12, 9, 22, 0, tzinfo=UTC)  # Thu 2026-12-10 00:00 in Israel


@pytest.fixture(autouse=True)
def server_token(internal: dict[str, str]) -> None:
    """Sets INTERNAL_TOKEN, the server's side of the token the calls below send."""


def internal_get(client: TestClient, path: str, **params: Any) -> Any:
    return client.get(path, params=params, headers={"X-Internal-Token": TEST_INTERNAL_TOKEN})


def address(client: TestClient, user_id: object, purpose: str | None = "reminder") -> Any:
    """insight-service's call for one user's address, with the purpose it names (or none)."""
    if purpose is None:
        return internal_get(client, f"/internal/users/{user_id}/email")
    return internal_get(client, f"/internal/users/{user_id}/email", purpose=purpose)


def stored_consent(client: TestClient, email: str) -> bool:
    with Session(client.app.state.engine) as session:
        return session.scalar(select(User.reminder_consent).where(User.email == email))


def user_id_of(client: TestClient, email: str) -> uuid.UUID:
    with Session(client.app.state.engine) as session:
        return session.scalar(select(User.id).where(User.email == email))


def moment(text: str) -> datetime:
    """A time from the JSON answer, as a moment (the answer may use Z or another offset)."""
    return datetime.fromisoformat(text)


def candidate_for(client: TestClient, email: str) -> dict[str, Any] | None:
    listed = internal_get(client, CANDIDATES).json()
    return next(
        (item for item in listed if item["user_id"] == str(user_id_of(client, email))), None
    )


# --- the box at signup -------------------------------------------------------------------------


def test_the_reminder_box_is_unticked_when_it_is_left_out(client: TestClient):
    assert signup(client).status_code == 201

    assert stored_consent(client, NOA_EMAIL) is False


def test_a_ticked_reminder_box_is_stored_and_the_account_is_still_logged_in(client: TestClient):
    response = signup(client, reminder_consent=True)

    assert response.status_code == 201
    assert stored_consent(client, NOA_EMAIL) is True
    assert client.get("/me").status_code == 200  # signup logs the user in, as before


def test_accepting_the_terms_alone_does_not_turn_reminders_on(client: TestClient):
    signup(client, consent=True)

    assert stored_consent(client, NOA_EMAIL) is False


def test_the_reminder_box_must_be_a_true_or_false_answer(client: TestClient):
    response = signup(client, reminder_consent="maybe")

    assert response.status_code == 422


def test_the_me_answer_shows_the_box_as_it_is_stored(client: TestClient):
    # The settings screen reads the switch from /me; the value is the one stored, not a copy.
    signup(client, reminder_consent=True)

    assert client.get("/me").json()["reminder_consent"] is True


def test_the_api_docs_say_the_terms_alone_never_enable_emails(client: TestClient):
    schemas = client.get("/openapi.json").json()["components"]["schemas"]

    signup_box = schemas["SignupIn"]["properties"]["reminder_consent"]["description"]
    switch = schemas["EmailPreferencesIn"]["properties"]["reminders"]["description"]

    assert "Accepting the Terms alone never enables emails." in signup_box
    assert "Accepting the Terms alone never turns them on." in switch


# --- the settings switch ------------------------------------------------------------------------


def test_the_switch_turns_reminders_on_and_off_for_the_signed_in_account(client: TestClient):
    signup(client)

    on = client.patch(PREFERENCES, json={"reminders": True})
    assert on.status_code == 200
    assert on.json() == {"reminders": True}
    assert stored_consent(client, NOA_EMAIL) is True

    off = client.patch(PREFERENCES, json={"reminders": False})
    assert off.status_code == 200
    assert off.json() == {"reminders": False}
    assert stored_consent(client, NOA_EMAIL) is False


def test_turning_reminders_on_makes_the_account_a_candidate_and_off_removes_it(client: TestClient):
    signup(client)

    client.patch(PREFERENCES, json={"reminders": True})
    assert candidate_for(client, NOA_EMAIL) is not None

    client.patch(PREFERENCES, json={"reminders": False})
    assert candidate_for(client, NOA_EMAIL) is None


def test_the_switch_needs_a_signed_in_user(client: TestClient):
    response = client.patch(PREFERENCES, json={"reminders": True})

    assert response.status_code == 401
    assert_error_format(response.json())


def test_the_switch_changes_only_the_account_that_is_signed_in(client: TestClient):
    signup(client, reminder_consent=True)  # Noa: reminders on
    signup(client, email=NOA_SECOND_EMAIL)  # the second account is now the signed-in one
    sign_in(client, NOA_EMAIL)  # back to Noa

    client.patch(PREFERENCES, json={"reminders": False})

    assert stored_consent(client, NOA_EMAIL) is False
    assert stored_consent(client, NOA_SECOND_EMAIL) is False  # never reached: it was already off


def test_the_switch_is_refused_for_an_account_being_deleted(client: TestClient):
    user = signup(client).json()
    begin_deleting(client, user["id"])

    response = client.patch(PREFERENCES, json={"reminders": True})

    assert response.status_code == 409
    assert stored_consent(client, NOA_EMAIL) is False


def test_the_switch_takes_a_true_or_false_and_no_other_field(client: TestClient):
    signup(client)

    assert client.patch(PREFERENCES, json={"reminders": "maybe"}).status_code == 422
    assert client.patch(PREFERENCES, json={}).status_code == 422
    # Another user's id cannot be named: the body has no such field.
    other = {"reminders": True, "user_id": str(uuid.uuid4())}
    assert client.patch(PREFERENCES, json=other).status_code == 422
    assert stored_consent(client, NOA_EMAIL) is False


# --- reminder candidates ------------------------------------------------------------------------


def test_the_candidates_list_is_empty_without_consent(client: TestClient):
    signup(client)

    assert internal_get(client, CANDIDATES).json() == []


def test_a_consenting_user_is_a_candidate_with_what_the_reminder_rules_need(client: TestClient):
    signup(client, reminder_consent=True)

    item = candidate_for(client, NOA_EMAIL)

    assert item["user_id"] == str(user_id_of(client, NOA_EMAIL))
    assert moment(item["registered_at"]) == NOW
    assert item["last_conversation_at"] is None
    assert item["minutes_left"] == 50
    assert moment(item["next_reset_at"]) == NEXT_RESET


def test_the_candidate_answer_carries_no_email_address(client: TestClient):
    signup(client, reminder_consent=True)

    (item,) = internal_get(client, CANDIDATES).json()

    assert "email" not in item
    assert NOA_EMAIL not in str(item)


def test_the_last_conversation_is_the_last_message_of_any_part(
    client: TestClient, clock: FakeClock
):
    signup(client, reminder_consent=True)
    part_id = start_part(client)
    send(client, part_id, "Synthetic first message.")
    clock.advance(timedelta(minutes=3))
    send(client, part_id, "Synthetic second message.")

    item = candidate_for(client, NOA_EMAIL)

    assert moment(item["last_conversation_at"]) == NOW + timedelta(minutes=3)
    assert part_row(client, part_id).last_activity_at == NOW + timedelta(minutes=3)


def test_minutes_left_are_counted_from_the_week_row(client: TestClient, clock: FakeClock):
    signup(client, reminder_consent=True)
    part_id = start_part(client)
    send(client, part_id, "Synthetic first message.")
    clock.advance(timedelta(minutes=3))
    send(client, part_id, "Synthetic second message.")  # 3 minutes counted: 47 left

    assert candidate_for(client, NOA_EMAIL)["minutes_left"] == 47


def test_a_used_up_week_has_no_minutes_left(client: TestClient):
    signup(client, reminder_consent=True)
    user_id = user_id_of(client, NOA_EMAIL)
    start_part(client)
    with Session(client.app.state.engine) as session:
        session.scalar(select(Week).where(Week.user_id == user_id)).seconds_used = 3000
        session.commit()

    assert candidate_for(client, NOA_EMAIL)["minutes_left"] == 0


def test_a_new_week_starts_at_fifty_minutes_even_after_a_used_up_one(
    client: TestClient, clock: FakeClock
):
    signup(client, reminder_consent=True)
    user_id = user_id_of(client, NOA_EMAIL)
    start_part(client)
    with Session(client.app.state.engine) as session:
        session.scalar(select(Week).where(Week.user_id == user_id)).seconds_used = 3000
        session.commit()
    clock.advance(ONE_WEEK)  # the reset: the week after has no row yet

    item = candidate_for(client, NOA_EMAIL)

    assert item["minutes_left"] == 50
    assert moment(item["next_reset_at"]) == NEXT_RESET + ONE_WEEK


def test_listing_candidates_creates_no_week_row(client: TestClient):
    signup(client, reminder_consent=True)

    internal_get(client, CANDIDATES)

    with Session(client.app.state.engine) as session:
        assert session.scalars(select(Week)).all() == []


def test_a_user_being_deleted_is_not_a_candidate(client: TestClient):
    user = signup(client, reminder_consent=True).json()

    begin_deleting(client, user["id"])

    assert internal_get(client, CANDIDATES).json() == []


def test_the_candidates_need_the_internal_token(client: TestClient):
    signup(client, reminder_consent=True)

    response = client.get(CANDIDATES, headers={})

    assert response.status_code == 404


def test_accepting_the_terms_alone_gives_no_reminders(client: TestClient):
    # The Terms accepted, the reminder box left out: insight-service is told of no one and gets no
    # address to send to, so the heartbeat sends nothing for this account.
    user = signup(client, consent=True).json()

    assert internal_get(client, CANDIDATES).json() == []
    response = address(client, user["id"], "reminder")
    assert response.status_code == 404


# --- the address, at send time ------------------------------------------------------------------


def test_a_reminder_address_is_given_to_insight_service_for_a_consenting_user(client: TestClient):
    signup(client, reminder_consent=True)
    user_id = user_id_of(client, NOA_EMAIL)

    response = address(client, user_id, "reminder")

    assert response.status_code == 200
    assert response.json() == {"email": NOA_EMAIL}


def test_a_reminder_address_is_not_given_when_reminders_are_off(client: TestClient):
    signup(client)  # not turned on
    user_id = user_id_of(client, NOA_EMAIL)

    response = address(client, user_id, "reminder")

    assert response.status_code == 404
    assert_error_format(response.json())


def test_a_reminder_address_stops_once_reminders_are_switched_off(client: TestClient):
    signup(client, reminder_consent=True)
    user_id = user_id_of(client, NOA_EMAIL)
    client.patch(PREFERENCES, json={"reminders": False})

    assert address(client, user_id, "reminder").status_code == 404


def test_a_progress_address_needs_a_progress_request_first(client: TestClient):
    signup(client, reminder_consent=True)
    user_id = user_id_of(client, NOA_EMAIL)

    response = address(client, user_id, "progress")

    assert response.status_code == 404
    assert_error_format(response.json())


def test_an_unknown_purpose_is_a_422(client: TestClient):
    signup(client, reminder_consent=True)
    user_id = user_id_of(client, NOA_EMAIL)

    response = address(client, user_id, "marketing")

    assert response.status_code == 422
    assert_error_format(response.json())


def test_a_missing_purpose_is_a_422(client: TestClient):
    signup(client, reminder_consent=True)
    user_id = user_id_of(client, NOA_EMAIL)

    response = address(client, user_id, None)

    assert response.status_code == 422


def test_an_unknown_user_has_no_address(client: TestClient):
    response = address(client, uuid.uuid4(), "reminder")

    assert response.status_code == 404


def test_a_user_being_deleted_has_no_address_to_give(client: TestClient):
    user = signup(client, reminder_consent=True).json()
    begin_deleting(client, user["id"])

    response = address(client, user["id"], "reminder")

    assert response.status_code == 404


def test_the_address_needs_the_internal_token(client: TestClient):
    signup(client, reminder_consent=True)
    user_id = user_id_of(client, NOA_EMAIL)

    response = client.get(
        f"/internal/users/{user_id}/email", params={"purpose": "reminder"}, headers={}
    )

    assert response.status_code == 404


def test_a_second_account_without_reminders_never_shows_up(client: TestClient):
    signup(client, reminder_consent=True)
    signup(client, email=NOA_SECOND_EMAIL)

    listed = internal_get(client, CANDIDATES).json()

    assert [item["user_id"] for item in listed] == [str(user_id_of(client, NOA_EMAIL))]
    assert stored_consent(client, NOA_SECOND_EMAIL) is False
    assert stored_consent(client, NOA_EMAIL) is True
