"""GET /internal/users/{id}/card-prefs: the user's own helped and not-helped cards, from their
summaries. Synthetic data only (persona "Noa").
"""

import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import DeletedUser, PartSummary
from helpers import NOW, USER_ID, WEEK_ID

PREFS = "/internal/users/{user_id}/card-prefs"


def part_summary(days_ago: int, helped: list[int], not_helped: list[int]) -> PartSummary:
    return PartSummary(
        part_id=uuid.uuid4(),
        week_id=WEEK_ID,
        user_id=USER_ID,
        topics="Synthetic topic.",
        feelings=[],
        helped_cards=helped,
        not_helped_cards=not_helped,
        user_tips=[],
        skipped_llm=False,
        created_at=NOW - timedelta(days=days_ago),
    )


def test_the_cards_of_all_summaries_are_listed_helped_and_not_helped(
    client: TestClient, db: Session
):
    db.add_all([part_summary(3, [1, 2], []), part_summary(1, [], [5])])
    db.commit()

    body = client.get(PREFS.format(user_id=USER_ID)).json()

    assert body == {"helped": [1, 2], "not_helped": [5]}


def test_the_latest_summary_decides_a_card_in_both_lists(client: TestClient, db: Session):
    db.add_all([part_summary(5, [3], []), part_summary(1, [], [3])])
    db.commit()

    body = client.get(PREFS.format(user_id=USER_ID)).json()

    assert body == {"helped": [], "not_helped": [3]}


def test_a_later_helped_summary_moves_a_card_back_to_helped(client: TestClient, db: Session):
    db.add_all([part_summary(5, [], [4]), part_summary(1, [4], [])])
    db.commit()

    body = client.get(PREFS.format(user_id=USER_ID)).json()

    assert body == {"helped": [4], "not_helped": []}


def test_within_one_summary_a_card_in_both_lists_counts_as_not_helped(
    client: TestClient, db: Session
):
    db.add(part_summary(1, [7], [7]))
    db.commit()

    body = client.get(PREFS.format(user_id=USER_ID)).json()

    assert body == {"helped": [], "not_helped": [7]}


def test_a_user_with_no_summaries_has_empty_preferences(client: TestClient):
    body = client.get(PREFS.format(user_id=uuid.uuid4())).json()

    assert body == {"helped": [], "not_helped": []}


def test_a_deleted_user_has_empty_preferences_even_with_rows(client: TestClient, db: Session):
    db.add(part_summary(1, [2], [6]))
    db.add(DeletedUser(user_id=USER_ID, deleted_at=NOW))
    db.commit()

    body = client.get(PREFS.format(user_id=USER_ID)).json()

    assert body == {"helped": [], "not_helped": []}
