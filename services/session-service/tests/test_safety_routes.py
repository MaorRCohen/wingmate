"""POST /safety/check-in: the score picks the band. The part must be the user's own active part."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.budget import Budget
from app.db import Part, User
from app.safety.classifier import Level
from app.safety.crisis import CrisisService
from app.safety.decision import assess
from app.safety.texts import HELP_THANKS
from app.service import AccountService
from fakes import FakeClassifier
from helpers import NOA_EMAIL, FakeClock, assert_error_format, signup, use_up_the_budget


@pytest.fixture
def part_id(client: TestClient) -> str:
    signup(client)
    return client.post("/parts").json()["id"]


def _check_in(client: TestClient, part_id: str, score: int):
    return client.post("/safety/check-in", json={"part_id": part_id, "score": score})


def _put_in_crisis(db: Session, clock: FakeClock, budget: Budget, settings, part_id: str):
    user = AccountService(db, clock).find_by_email(NOA_EMAIL)
    crisis = CrisisService(db, clock, settings, budget)
    assessment = assess(
        "Noa writes something", [], careful_mode=False, classifier=FakeClassifier(Level.CURRENT)
    )
    crisis.record_outcome(user, db.get(Part, uuid.UUID(part_id)), assessment)


@pytest.mark.parametrize(
    ("score", "band"),
    [(0, "help"), (3, "help"), (4, "careful"), (6, "careful"), (7, "normal"), (10, "normal")],
)
def test_the_score_picks_the_band(client: TestClient, part_id: str, score: int, band: str):
    response = _check_in(client, part_id, score)

    assert response.status_code == 200
    assert response.json()["band"] == band


def test_the_help_band_answers_with_the_thanks_text(client: TestClient, part_id: str):
    response = _check_in(client, part_id, 2)

    assert response.json() == {"band": "help", "message": HELP_THANKS}


def test_the_help_band_keeps_the_crisis(
    client: TestClient, part_id: str, db: Session, clock, budget, settings
):
    _put_in_crisis(db, clock, budget, settings, part_id)

    _check_in(client, part_id, 3)

    db.expire_all()
    assert db.get(Part, uuid.UUID(part_id)).crisis_since is not None


def test_the_careful_band_clears_the_crisis_and_turns_on_careful_mode(
    client: TestClient, part_id: str, db: Session, clock, budget, settings
):
    _put_in_crisis(db, clock, budget, settings, part_id)

    _check_in(client, part_id, 5)

    db.expire_all()
    part = db.get(Part, uuid.UUID(part_id))
    assert part.crisis_since is None
    assert part.careful_mode is True


def test_the_normal_band_clears_the_crisis_and_keeps_careful_mode_on(
    client: TestClient, part_id: str, db: Session, clock, budget, settings
):
    _check_in(client, part_id, 5)  # careful mode on
    _put_in_crisis(db, clock, budget, settings, part_id)

    _check_in(client, part_id, 9)

    db.expire_all()
    part = db.get(Part, uuid.UUID(part_id))
    assert part.crisis_since is None
    assert part.careful_mode is True


def test_another_users_part_is_not_found(client: TestClient, noa_second, budget, db: Session):
    signup(client)
    other_part, _ = budget.start_or_get_part(noa_second)

    response = _check_in(client, str(other_part.id), 5)

    assert response.status_code == 404
    assert_error_format(response.json())


def test_a_paused_part_is_a_conflict(client: TestClient, part_id: str):
    client.post(f"/parts/{part_id}/pause")

    response = _check_in(client, part_id, 5)

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "part is not active"
    assert_error_format(response.json())


def test_a_closed_part_is_a_conflict(client: TestClient, part_id: str, db: Session, clock, budget):
    user = db.scalar(select(User).where(User.email == NOA_EMAIL))
    use_up_the_budget(budget, clock, user)  # closes the week and its active part

    response = _check_in(client, part_id, 5)

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "part is not active"
    assert_error_format(response.json())


@pytest.mark.parametrize("score", [-1, 11])
def test_a_score_outside_zero_to_ten_is_refused(client: TestClient, part_id: str, score: int):
    response = _check_in(client, part_id, score)

    assert response.status_code == 422
    assert_error_format(response.json())


def test_check_in_needs_a_session(client: TestClient, part_id: str):
    client.cookies.clear()

    response = _check_in(client, part_id, 5)

    assert response.status_code == 401
    assert_error_format(response.json())
