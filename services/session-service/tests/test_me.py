from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.security import issue_token
from app.terms import TERMS_VERSION
from helpers import NOA_EMAIL, NOW, SESSION_COOKIE, FakeClock, signup

PROFILE_FIELDS = {
    "id",
    "email",
    "birth_year",
    "consent_at",
    "terms_version",
    "address_form",
    "theme",
    "avatar",
    "is_premium",
    "reminder_consent",
    "display_name",
    "onboarding_done",
}


def assert_unauthorized(response) -> None:
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_me_returns_the_profile_and_never_the_password_hash(client: TestClient):
    signup(client)

    response = client.get("/me")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == PROFILE_FIELDS
    assert body["email"] == NOA_EMAIL
    assert body["birth_year"] == 1995
    assert body["terms_version"] == TERMS_VERSION
    assert datetime.fromisoformat(body["consent_at"]) == NOW


def test_me_without_a_cookie_is_401(client: TestClient):
    assert_unauthorized(client.get("/me"))


def test_me_with_a_garbage_cookie_is_401(client: TestClient):
    client.cookies.set(SESSION_COOKIE, "not-a-jwt")

    assert_unauthorized(client.get("/me"))


def test_me_with_a_tampered_token_is_401(client: TestClient):
    signup(client)
    head, payload, signature = client.cookies[SESSION_COOKIE].split(".")
    flipped = ("A" if signature[0] != "A" else "B") + signature[1:]
    client.cookies.clear()  # httpx would keep the signup cookie next to the new one
    client.cookies.set(SESSION_COOKIE, f"{head}.{payload}.{flipped}")

    assert_unauthorized(client.get("/me"))


def test_me_with_a_token_signed_by_another_secret_is_401(client: TestClient):
    response = signup(client)
    forged = issue_token(
        user_id=response.json()["id"], secret="synthetic-other-secret-for-tests-only", now=NOW
    )
    client.cookies.clear()  # httpx would keep the signup cookie next to the forged one
    client.cookies.set(SESSION_COOKIE, forged)

    assert_unauthorized(client.get("/me"))


def test_token_is_valid_until_seven_days_after_login_then_401(client: TestClient, clock: FakeClock):
    signup(client)

    clock.advance(timedelta(days=7) - timedelta(seconds=1))
    assert client.get("/me").status_code == 200

    clock.advance(timedelta(seconds=1))
    assert_unauthorized(client.get("/me"))
