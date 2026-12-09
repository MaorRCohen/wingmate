"""The rules a part summary is built from. No database, no model, no network: all of it is checked
by tests.

A part is summarized by the model only when it has at least MIN_USER_MESSAGES user messages. The
cards a person did not find helpful come from the conversation itself, not from the model: a user
message with reaction no_help names the cards of the reply just before it.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Protocol

from wingmate_common.feelings import feeling
from wingmate_common.strengths import strength

from app.model import StrengthDraft, SummaryDraft, TipDraft
from app.session_client import FactIn, TranscriptMessage


class PartSummaryLike(Protocol):
    """What a week's rollup reads from a part's summary: a row of part_summary, or a stand-in."""

    feelings: list[str]
    helped_cards: list[int]
    not_helped_cards: list[int]


MIN_USER_MESSAGES = 2
MAX_TIPS = 5
TOPICS_MAX_CHARS = 400
TIP_MAX_CHARS = 300
MAX_STRENGTHS = 2
HOW_MAX_CHARS = 300
MEMORY_TEXT_MAX_CHARS = 400  # session-service accepts at most 500; the prefix stays well under
HELPED_PREFIX = "עזר לה: "
NOT_HELPED_PREFIX = "לא עזר לה: "


@dataclass(frozen=True)
class Summary:
    topics: str
    feelings: list[str] = field(default_factory=list)
    helped_cards: list[int] = field(default_factory=list)
    not_helped_cards: list[int] = field(default_factory=list)
    user_tips: list[str] = field(default_factory=list)
    skipped_llm: bool = False
    # Up to MAX_STRENGTHS, each {"id": ..., "how": ...}. "how" is internal only.
    strengths: list[dict[str, str]] = field(default_factory=list)


def user_message_count(messages: list[TranscriptMessage]) -> int:
    return sum(1 for message in messages if message.role == "user")


def cited_titles(messages: list[TranscriptMessage]) -> dict[int, str]:
    """Every research card the replies of this part cited, with the title the reply showed."""
    titles: dict[int, str] = {}
    for message in messages:
        if message.role != "assistant":
            continue
        for card in message.cited_cards:
            titles.setdefault(card.card_id, card.title)
    return titles


def not_helped_card_ids(messages: list[TranscriptMessage]) -> list[int]:
    """The cards of the reply just before each no_help message, in order, each card once."""
    found: list[int] = []
    for index, message in enumerate(messages):
        if message.role != "user" or message.reaction != "no_help" or index == 0:
            continue
        before = messages[index - 1]
        if before.role != "assistant":
            continue
        for card_id in before.cited_card_ids:
            if card_id not in found:
                found.append(card_id)
    return found


def skipped_summary(messages: list[TranscriptMessage]) -> Summary:
    """A part too short for the model: only the cards from no_help messages, which need no model."""
    return Summary(
        topics="",
        not_helped_cards=not_helped_card_ids(messages),
        skipped_llm=True,
    )


def checked_summary(draft: SummaryDraft, messages: list[TranscriptMessage]) -> Summary:
    """The model's answer, kept only where it is valid for this part.

    A helped card must have been cited in this part. A feeling must be an id of the closed list.
    A tip is kept only if its message_index names a user message of this part (see _tips).
    """
    cited = set(cited_titles(messages))
    return Summary(
        topics=draft.topics.strip()[:TOPICS_MAX_CHARS],
        feelings=_unique(item for item in draft.feelings if _is_feeling(item)),
        helped_cards=_unique(card for card in draft.helped_cards if card in cited),
        not_helped_cards=not_helped_card_ids(messages),
        user_tips=_tips(draft.user_tips, messages),
        strengths=_strengths(draft.strengths),
    )


def build_prompt(messages: list[TranscriptMessage]) -> str:
    """The conversation and the cards it cited, for the model. Text only: nothing is logged.

    Each message starts with its number in brackets, which is the message_index a tip cites.
    """
    lines = ["Conversation of one part, oldest first:", "<conversation>"]
    for index, message in enumerate(messages):
        speaker = "user" if message.role == "user" else "agent"
        cards = ""
        if message.cited_card_ids:
            cards = " [cards: " + ", ".join(str(card) for card in message.cited_card_ids) + "]"
        lines.append(f"[{index}] {speaker}: {message.text}{cards}")
    lines += ["</conversation>", "", "Research cards cited in this part (id: title):", "<cards>"]
    lines += [f"{card_id}: {title}" for card_id, title in cited_titles(messages).items()]
    lines.append("</cards>")
    return "\n".join(lines)


def memory_facts(summary: Summary, titles: dict[int, str], part_id: uuid.UUID) -> list[FactIn]:
    """One fact per card the person did not find helpful, one per card that helped, one per tip
    (the tips are marked as the user's own words). Cards with no title are skipped."""
    facts: list[FactIn] = []
    for card_id in summary.not_helped_cards:
        if card_id in titles:
            facts.append(_fact("preference", NOT_HELPED_PREFIX, titles[card_id], part_id))
    for card_id in summary.helped_cards:
        if card_id in titles:
            facts.append(_fact("preference", HELPED_PREFIX, titles[card_id], part_id))
    for tip in summary.user_tips:
        facts.append(
            FactIn(
                kind="fact",
                text=tip[:MEMORY_TEXT_MAX_CHARS],
                source_part_id=part_id,
                source="user",
            )
        )
    return facts


@dataclass(frozen=True)
class WeekRollup:
    feelings: list[str]
    helped_cards: list[int]
    not_helped_cards: list[int]


def week_rollup(parts: Iterable[PartSummaryLike]) -> WeekRollup:
    """The union of the week's part summaries, in order, each item once. No model is used."""
    feelings: list[str] = []
    helped: list[int] = []
    not_helped: list[int] = []
    for part in parts:
        feelings += [item for item in part.feelings if item not in feelings]
        helped += [item for item in part.helped_cards if item not in helped]
        not_helped += [item for item in part.not_helped_cards if item not in not_helped]
    return WeekRollup(feelings=feelings, helped_cards=helped, not_helped_cards=not_helped)


@dataclass(frozen=True)
class CardPreferences:
    helped: list[int]
    not_helped: list[int]


def card_preferences(parts: Iterable[PartSummaryLike]) -> CardPreferences:
    """The user's own card preferences, from all their part summaries.

    The parts are read oldest first, so the latest summary decides: a card that a later summary
    lists as helped (or not helped) moves to that list and leaves the other one. Within one
    summary, a card in both lists counts as not helped (the conversation's own evidence wins over
    the model's guess).
    """
    helped: set[int] = set()
    not_helped: set[int] = set()
    for part in parts:
        for card in part.helped_cards:
            helped.add(card)
            not_helped.discard(card)
        for card in part.not_helped_cards:
            not_helped.add(card)
            helped.discard(card)
    return CardPreferences(helped=sorted(helped), not_helped=sorted(not_helped))


def _fact(kind: str, prefix: str, title: str, part_id: uuid.UUID) -> FactIn:
    text = (prefix + title)[:MEMORY_TEXT_MAX_CHARS]
    return FactIn(kind=kind, text=text, source_part_id=part_id)


def _tips(tips: Iterable[TipDraft], messages: list[TranscriptMessage]) -> list[str]:
    """The tips that are the user's own words, stripped, empty ones dropped, capped.

    A tip is the user's only if its message_index names a message of this part that is a user
    message. A missing or out-of-range index, or an agent's message, drops the tip. The source
    check runs before the cap, so dropped tips never use up a place.
    """
    kept: list[str] = []
    for tip in tips:
        if not _is_user_message(tip.message_index, messages):
            continue
        text = tip.text.strip()
        if text:
            kept.append(text[:TIP_MAX_CHARS])
    return kept[:MAX_TIPS]


def _strengths(drafts: Iterable[StrengthDraft]) -> list[dict[str, str]]:
    """The strengths whose id is in the closed list, each id once, at most MAX_STRENGTHS. A
    strength with no note on how it was shown keeps an empty note."""
    kept: list[dict[str, str]] = []
    for item in drafts:
        if len(kept) == MAX_STRENGTHS:
            break
        if not _is_strength(item.id) or any(entry["id"] == item.id for entry in kept):
            continue
        kept.append({"id": item.id, "how": item.how.strip()[:HOW_MAX_CHARS]})
    return kept


def _is_strength(item: str) -> bool:
    try:
        strength(item)
    except ValueError:
        return False
    return True


def _is_user_message(index: int | None, messages: list[TranscriptMessage]) -> bool:
    if index is None or not 0 <= index < len(messages):
        return False
    return messages[index].role == "user"


def _is_feeling(item: str) -> bool:
    try:
        feeling(item)
    except ValueError:
        return False
    return True


def _unique[T](items: Iterable[T]) -> list[T]:
    found: list[T] = []
    for item in items:
        if item not in found:
            found.append(item)
    return found
