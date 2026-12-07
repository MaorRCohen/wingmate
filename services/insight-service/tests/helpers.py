"""Constants and builders shared by the tests. Synthetic values only (persona "Noa")."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from app.session_client import CitedCard, PartTranscript, TranscriptMessage

# A test value only, never a real secret.
TEST_INTERNAL_TOKEN = "synthetic-internal-token-for-tests-only"
NOW = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)
USER_ID = uuid.UUID("00000000-0000-4000-8000-00000000a001")  # Noa
WEEK_ID = uuid.UUID("00000000-0000-4000-8000-00000000b001")


def new_part_id() -> uuid.UUID:
    return uuid.uuid4()


def user_says(text: str, reaction: str = "none", minutes: int = 0) -> TranscriptMessage:
    return TranscriptMessage(
        role="user",
        text=text,
        at=NOW + timedelta(minutes=minutes),
        reaction=reaction,
    )


def app_replies(
    text: str,
    cards: tuple[tuple[int, str], ...] = (),
    minutes: int = 0,
) -> TranscriptMessage:
    """An assistant message that cites the given (card_id, title) pairs."""
    return TranscriptMessage(
        role="assistant",
        text=text,
        at=NOW + timedelta(minutes=minutes),
        cited_card_ids=[card_id for card_id, _ in cards],
        cited_cards=[CitedCard(card_id=card_id, title=title) for card_id, title in cards],
    )


def transcript_of(
    messages: list[TranscriptMessage],
    *,
    user_id: uuid.UUID = USER_ID,
    week_id: uuid.UUID = WEEK_ID,
    status: str = "paused",
) -> PartTranscript:
    return PartTranscript(
        user_id=user_id,
        week_id=week_id,
        status=status,
        messages=messages,
        agreed_task=None,
    )
