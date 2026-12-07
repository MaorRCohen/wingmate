"""Checks a model reply against the sources it was given, before the user sees it.

The model answers with a ReplyDraft. Source ids (R1, M1, ...) it names that do not exist are
dropped from the text and from the list. Advice needs at least one valid citation; without one,
check() returns feedback for the caller to send back once. What happens after a second failure is
the caller's.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from app.agent.retrieval import MemorySource, Source

# A source id as the model writes it in the text: a letter and a number in square brackets.
MARKER = re.compile(r"\[([A-Z]\d+)\]")

# A memory's marker, such as [M1]. Memories are cited by id in cited_ids only: a marker that still
# reaches the text is removed by strip_memory_markers. Research markers ([R1]) stay in the text.
MEMORY_MARKER = re.compile(r"\[M\d+\]")
# The spaces a removed marker leaves behind are tidied in two separate steps. A space before
# punctuation goes; it is matched from its first space only, so the scan stays linear. A run of
# spaces then becomes one space.
SPACE_BEFORE_PUNCTUATION = re.compile(r"(?<! ) +(?=[.,;:!?])")
REPEATED_SPACES = re.compile(r" {2,}")

# The agent never talks about this app's Premium, its minutes or its subscription: the app shows
# those. Only phrases about the app are caught. Ordinary words (a budget, a membership, minutes in
# advice) are fine. Hebrew phrases match as written; the minutes phrase allows a number in between.
APP_TALK = re.compile(
    r"premium|wingmate|פרימיום|פרמיום|המנוי שלך|הדקות שלנו"
    r"|נשארו\s+ל(?:נו|ך)[^.!?\n]{0,40}?דק(?:ה|ות)",
    re.IGNORECASE,
)
APP_TALK_FEEDBACK = (
    "Do not talk about Premium, Wingmate, your subscription or our minutes: the app shows those. "
    "Rewrite the reply without them, talking about the user's life instead."
)


class ReplyDraft(BaseModel):
    """The model's reply, as a structured output. Its field descriptions go to the model."""

    text: str = Field(
        description="The reply to the user. Put a source id in square brackets after the claim it "
        "supports, such as [R1]."
    )
    cited_ids: list[str] = Field(
        default_factory=list,
        description="The ids of the sources the reply cites, such as R1. Only ids from the list.",
    )
    gives_advice: bool = Field(
        default=False,
        description="True only when the reply suggests a method or a step.",
    )
    task_report: Literal["done", "skipped"] | None = Field(
        default=None,
        description="Only when the person clearly said how the open task from earlier went: done "
        "if they did it, skipped if they did not do it or do not want to. Otherwise null.",
    )
    agreed_task: str | None = Field(
        default=None,
        description="Only in the last minutes of the week: the one small real-world task the user "
        "has agreed to in this conversation, in their own words. Otherwise null.",
    )


@dataclass(frozen=True)
class Verdict:
    text: str  # the reply with unknown source ids removed
    cited_ids: list[str]  # valid source ids the reply cites, in source order
    feedback: str | None  # set when the reply must be asked again; the message for the model


def check(draft: ReplyDraft, sources: Sequence[Source | MemorySource]) -> Verdict:
    valid = [source.id for source in sources]
    known = set(valid)
    named = [*draft.cited_ids, *MARKER.findall(draft.text)]
    cited = [source_id for source_id in valid if source_id in named]
    unknown = _unique(item for item in named if item not in known)
    parts: list[str] = []
    if draft.gives_advice and not cited:
        parts.append(_feedback(unknown, valid))
    if APP_TALK.search(draft.text):
        parts.append(APP_TALK_FEEDBACK)
    feedback = " ".join(parts) or None
    return Verdict(
        text=_without_unknown(draft.text, known),
        cited_ids=cited,
        feedback=feedback,
    )


def strip_memory_markers(text: str) -> str:
    """The text with every memory marker removed; research markers and everything else stay.

    When a marker goes, the spaces are tidied: a space before punctuation is removed and a run of
    spaces becomes one. Line breaks are never changed, and a marker at the start leaves no space at
    the start.
    """
    if not MEMORY_MARKER.search(text):
        return text
    kept = MEMORY_MARKER.sub("", text)
    kept = SPACE_BEFORE_PUNCTUATION.sub("", kept)
    return REPEATED_SPACES.sub(" ", kept).strip(" \t")


def _feedback(unknown: list[str], valid: list[str]) -> str:
    if not valid:
        return (
            "There are no sources for this message, so you may not give advice. Listen and reflect "
            "instead, and set gives_advice to false."
        )
    allowed = ", ".join(valid)
    parts: list[str] = []
    if unknown:
        listed = ", ".join(f"[{item}]" for item in unknown)
        parts.append(f"You cited {listed}, which does not exist. You may only cite {allowed}.")
    parts.append(
        "Your reply gives advice but cites no source. Cite at least one of "
        f"{allowed} in square brackets, or set gives_advice to false."
    )
    return " ".join(parts)


def _without_unknown(text: str, known: set[str]) -> str:
    if all(item in known for item in MARKER.findall(text)):
        return text  # nothing is dropped, so the reply keeps its spacing exactly
    kept = MARKER.sub(lambda match: match.group(0) if match.group(1) in known else "", text)
    # A run of spaces is matched from its first space only, so the scan stays linear.
    kept = re.sub(r"(?<! ) +(?=[.,;:!?])", "", kept)
    return re.sub(r" {2,}", " ", kept).strip()


def _unique(items: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(items))
