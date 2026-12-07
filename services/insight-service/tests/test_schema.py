"""Database rules of the insight tables. Synthetic data only. Runs against TEST_DATABASE_URL."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import EmailOutbox, PartSummary, WeekTask

NOW = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)


def test_a_task_status_is_open_done_or_skipped(db: Session):
    db.add(
        WeekTask(
            week_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            text="Synthetic task",
            status="later",
            created_at=NOW,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()


def test_a_part_has_at_most_one_summary(db: Session):
    part_id = uuid.uuid4()
    for _ in range(2):
        db.add(
            PartSummary(
                part_id=part_id,
                week_id=uuid.uuid4(),
                user_id=uuid.uuid4(),
                topics="Synthetic topic",
                feelings=[],
                helped_cards=[],
                not_helped_cards=[],
                user_tips=[],
                skipped_llm=True,
                created_at=NOW,
            )
        )

    with pytest.raises(IntegrityError):
        db.commit()


def outbox_row(**overrides) -> EmailOutbox:
    fields = {
        "user_id": uuid.uuid4(),
        "kind": "reminder",
        "period_key": "2026-12-07",
        "status": "pending",
        "attempts": 0,
        "body_text": "Synthetic text",
        "created_at": NOW,
    }
    fields.update(overrides)
    return EmailOutbox(id=uuid.uuid4(), **fields)


def test_an_outbox_status_is_pending_sent_failed_or_skipped(db: Session):
    db.add(outbox_row(status="later"))

    with pytest.raises(IntegrityError):
        db.commit()


def test_an_outbox_kind_is_reminder_or_progress(db: Session):
    db.add(outbox_row(kind="weekly"))

    with pytest.raises(IntegrityError):
        db.commit()


def test_one_outbox_row_per_user_kind_and_period(db: Session):
    user_id = uuid.uuid4()
    db.add(outbox_row(user_id=user_id))
    db.commit()
    db.add(outbox_row(user_id=user_id))  # the same day, the same kind

    with pytest.raises(IntegrityError):
        db.commit()
