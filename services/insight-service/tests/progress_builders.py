"""Builders for progress-email tests: talks and tasks across four to eight weeks. Synthetic data."""

import uuid
from datetime import UTC, datetime, timedelta

from app.progress_report import TalkFacts

START = datetime(2026, 11, 1, 10, 0, tzinfo=UTC)
WEEKS = [uuid.UUID(f"00000000-0000-4000-8000-00000000c00{n}") for n in range(1, 9)]
NO_TITLES: dict[int, str] = {}


def week_at(index: int, hour: int = 10) -> datetime:
    return START + timedelta(days=7 * index) + timedelta(hours=hour - 10)


def talk(
    index: int,
    feelings=(),
    strengths=(),
    helped=(),
    tips=(),
    hour: int = 10,
    part: int = 0,
) -> TalkFacts:
    return TalkFacts(
        part_id=uuid.UUID(int=index * 100 + part + 1),
        week_id=WEEKS[index],
        at=week_at(index, hour),
        feelings=tuple(feelings),
        strengths=tuple(strengths),
        helped_cards=tuple(helped),
        user_tips=tuple(tips),
    )


def four_weeks(*extra: TalkFacts) -> list[TalkFacts]:
    base = [
        talk(0, feelings=["loneliness", "sadness"], strengths=["bravery"], helped=[7]),
        talk(1, feelings=["loneliness"], strengths=["bravery"], helped=[7], hour=20),
        talk(2, feelings=["relief"], strengths=["bravery", "hope"], hour=20),
        talk(3, feelings=["relief", "hope"], strengths=["hope"], tips=["walks at night"]),
    ]
    return base + list(extra)


def add_talks(engine, user_id: uuid.UUID, talks, tasks=()) -> None:
    """Stores the talks as part summaries and the tasks as week tasks (synthetic rows)."""
    from sqlalchemy.orm import Session

    from app.db import PartSummary, WeekTask

    with Session(engine) as session:
        for item in talks:
            session.add(
                PartSummary(
                    id=uuid.uuid4(),
                    part_id=item.part_id,
                    week_id=item.week_id,
                    user_id=user_id,
                    topics="Synthetic topic",
                    feelings=list(item.feelings),
                    helped_cards=list(item.helped_cards),
                    not_helped_cards=[],
                    user_tips=list(item.user_tips),
                    skipped_llm=False,
                    strengths=[{"id": name, "how": "SECRET-NOTE"} for name in item.strengths],
                    created_at=item.at,
                )
            )
        for task in tasks:
            session.add(
                WeekTask(
                    id=uuid.uuid4(),
                    week_id=task.week_id,
                    user_id=user_id,
                    text=task.text,
                    status=task.status,
                    user_report=None,
                    created_at=START,
                )
            )
        session.commit()
