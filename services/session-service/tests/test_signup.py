from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db import SCHEMA, User
from app.service import AccountService
from app.terms import TERMS_VERSION
from helpers import (
    NOA_BIRTH_DATE,
    NOA_EMAIL,
    NOA_PASSWORD,
    NOW,
    SESSION_COOKIE,
    signup,
    signup_body,
)


def user_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User))


def test_signup_on_the_18th_birthday_creates_the_account_and_logs_in(client: TestClient):
    # The fake "today" is 2026-12-03, so someone born 2008-12-03 turns 18 today.
    response = signup(client, birth_date="2008-12-03")

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == NOA_EMAIL
    assert body["birth_year"] == 2008
    assert body["terms_version"] == TERMS_VERSION
    assert SESSION_COOKIE in response.cookies
    assert client.get("/me").status_code == 200  # signup logs the user in


def test_one_day_before_the_18th_birthday_is_refused(client: TestClient, db: Session):
    response = signup(client, birth_date="2008-12-04")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert SESSION_COOKIE not in response.cookies
    assert user_count(db) == 0


@pytest.mark.parametrize("field", ["confirm_18", "consent"])
def test_a_missing_confirmation_is_refused(client: TestClient, db: Session, field: str):
    body = signup_body()
    del body[field]

    response = client.post("/auth/signup", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert user_count(db) == 0


@pytest.mark.parametrize("field", ["confirm_18", "consent"])
def test_an_unticked_confirmation_is_refused(client: TestClient, db: Session, field: str):
    response = client.post("/auth/signup", json=signup_body(**{field: False}))

    assert response.status_code == 422
    assert user_count(db) == 0


def test_is_synthetic_cannot_be_set_through_the_api(client: TestClient, db: Session):
    response = client.post("/auth/signup", json=signup_body(is_synthetic=True))

    assert response.status_code == 422
    assert user_count(db) == 0


def test_password_must_be_at_least_8_characters(client: TestClient, db: Session):
    response = signup(client, password="1234567")

    assert response.status_code == 422
    assert user_count(db) == 0


def test_duplicate_email_in_another_case_is_a_conflict(client: TestClient):
    assert signup(client).status_code == 201
    client.cookies.clear()

    response = signup(client, email="NOA@Example.COM")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_email_is_stored_lowercase(client: TestClient, db: Session):
    response = signup(client, email="  Noa.Test@Example.COM ")

    assert response.status_code == 201
    assert response.json()["email"] == "noa.test@example.com"
    assert db.scalars(select(User)).one().email == "noa.test@example.com"


def test_signup_records_consent_time_and_terms_version(client: TestClient, db: Session):
    signup(client)

    user = db.scalars(select(User)).one()
    assert user.consent_at == NOW
    assert user.terms_version == "2026-12-11"


def test_only_the_birth_year_is_stored_never_the_full_date(client: TestClient, db: Session):
    signup(client, birth_date=NOA_BIRTH_DATE.isoformat())

    row = db.execute(text(f'SELECT * FROM {SCHEMA}."user"')).mappings().one()
    assert row["birth_year"] == 1995
    assert "birth_date" not in row
    for value in row.values():
        assert value != NOA_BIRTH_DATE
        assert NOA_BIRTH_DATE.isoformat() not in str(value)


def test_a_duplicate_that_slips_past_the_check_is_still_a_conflict(
    client: TestClient, monkeypatch
):
    assert signup(client).status_code == 201
    client.cookies.clear()
    # Simulate a race: the pre-check misses the existing row, the unique index catches it.
    monkeypatch.setattr(AccountService, "find_by_email", lambda self, email: None)

    response = signup(client)

    assert response.status_code == 409


def test_password_is_stored_only_as_an_argon2_hash(client: TestClient, db: Session):
    signup(client)

    stored_hash = db.scalars(select(User)).one().password_hash
    assert stored_hash.startswith("$argon2")
    assert NOA_PASSWORD not in stored_hash


def test_signup_response_never_contains_the_password_hash(client: TestClient):
    body = signup(client).json()

    assert "password_hash" not in body
    assert "password" not in body
    assert datetime.fromisoformat(body["consent_at"]) == NOW
