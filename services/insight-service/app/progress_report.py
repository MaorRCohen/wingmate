"""The progress report: every number and every choice in it, computed in code. No model, no network.

A progress email covers the last four weeks in which the person talked (WINDOW_WEEKS). The window
is the four most recent talk weeks in insight's own summaries, so each email reports on talks that
no earlier email covered (session-service asks for an email only after four more talk weeks).

- Numbers: talks, tasks done of total, weeks. Shares are over talks: the share of talks that had a
  hard feeling (or a good one), and the share of talks that showed a strength of each group. The
  first half of the window is its first two weeks, the last half its last two.
- Last talk: its feelings, and the week's task with how it went.
- What helped: the research cards the person found helpful most (titles from the transcripts) and
  one tip of hers, in her own words (a tip is rewritten in general words by the summary model).
- Growth: up to three points, one per rule, framed as a next step. A hard feeling that recurs (with
  the time of day when it is mostly in the evening), the latest unfinished task, and the strength
  group that changed least. Each point holds the values the text needs (see app.progress_text).

Strengths are shown by their virtue group only. A strength's "how" never reaches this module.
"""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from wingmate_common.feelings import FEELINGS, Group, feeling
from wingmate_common.strengths import VIRTUES, group_of, virtue

WINDOW_WEEKS = 4
HALF_WEEKS = 2
MAX_GROUPS = 4
MAX_HELPED = 2
MAX_GROWTH = 3
TOP_FEELINGS = 3
RECURRING_MIN_TALKS = 2
RECURRING_SHARE = 1 / 3
EVENING_SHARE = 2 / 3
EVENING_HOURS = range(18, 24)  # 18:00 up to midnight, local time
ZONE = ZoneInfo("Asia/Jerusalem")
EVENING_WORD = "בערב"
NO_FEELINGS_WORD = "רגשות שונים"
TASK_RESULT = {"done": "עמדת בה", "skipped": "דילגת עליה", "open": "היא עדיין פתוחה"}
FEELING_ORDER = {item.id: index for index, item in enumerate(FEELINGS)}
VIRTUE_ORDER = {item.id: index for index, item in enumerate(VIRTUES)}


TalkPredicate = Callable[["TalkFacts"], bool]


@dataclass(frozen=True)
class TalkFacts:
    """One paused part, as the report reads it: the summary's own columns, no transcript."""

    part_id: uuid.UUID
    week_id: uuid.UUID
    at: datetime  # when the talk was saved (its part was paused)
    feelings: tuple[str, ...]
    strengths: tuple[str, ...]  # ids only
    helped_cards: tuple[int, ...]
    user_tips: tuple[str, ...]


@dataclass(frozen=True)
class TaskFacts:
    week_id: uuid.UUID
    text: str
    status: Literal["open", "done", "skipped"]


@dataclass(frozen=True)
class Band:
    """A share over talks, in the first half and the last half of the window (0 to 1)."""

    first: float
    last: float


@dataclass(frozen=True)
class GroupLine:
    id: str
    label: str
    description: str
    band: Band


@dataclass(frozen=True)
class LastTalk:
    feelings: str  # the talk's feeling labels, as one phrase ("" when it named none)
    task_text: str | None
    task_result: str | None


@dataclass(frozen=True)
class Growth:
    """One growth point: its kind, and the slot values its text needs (see app.progress_text)."""

    kind: Literal["feeling", "task", "strength"]
    slots: dict[str, str]


@dataclass(frozen=True)
class Report:
    weeks: int
    talks: int
    tasks_done: int
    tasks_total: int
    hard: Band
    good: Band
    hard_examples: str  # up to three hard feelings, as labels, for the bar caption
    good_examples: str
    first_feelings: str  # the top feelings of the first half, as a phrase
    last_feelings: str  # the top feelings of the last half, as a phrase
    groups: tuple[GroupLine, ...]
    last_talk: LastTalk
    helped_titles: tuple[str, ...]
    tip: str | None
    growth: tuple[Growth, ...]


def build_report(
    talks: Iterable[TalkFacts],
    tasks: Iterable[TaskFacts],
    titles: Mapping[int, str],
) -> Report | None:
    """The report for the last WINDOW_WEEKS talk weeks, or None when the person has fewer."""
    ordered = sorted(talks, key=lambda talk: (talk.at, talk.week_id))
    weeks = window_weeks(ordered)
    if len(weeks) < WINDOW_WEEKS:
        return None
    window = [talk for talk in ordered if talk.week_id in weeks]
    halves = (
        [talk for talk in window if talk.week_id in weeks[:HALF_WEEKS]],
        [talk for talk in window if talk.week_id in weeks[HALF_WEEKS:]],
    )
    in_window = [task for task in tasks if task.week_id in weeks]
    groups = _groups(halves)
    return Report(
        weeks=len(weeks),
        talks=len(window),
        tasks_done=sum(1 for task in in_window if task.status == "done"),
        tasks_total=len(in_window),
        hard=_band(halves, lambda talk: _has_group(talk.feelings, Group.HARD)),
        good=_band(halves, lambda talk: _has_group(talk.feelings, Group.GOOD)),
        hard_examples=_top_labels(window, Group.HARD, TOP_FEELINGS),
        good_examples=_top_labels(window, Group.GOOD, TOP_FEELINGS),
        first_feelings=_top_labels(halves[0], None, 2) or NO_FEELINGS_WORD,
        last_feelings=_top_labels(halves[1], None, 2) or NO_FEELINGS_WORD,
        groups=groups,
        last_talk=_last_talk(window[-1], in_window),
        helped_titles=_helped_titles(window, titles),
        tip=_latest_tip(window),
        growth=_growth(window, in_window, weeks, groups),
    )


def window_weeks(talks: list[TalkFacts]) -> list[uuid.UUID]:
    """The last WINDOW_WEEKS talk weeks, oldest first. Talks are read in time order."""
    first_talk: dict[uuid.UUID, datetime] = {}
    for talk in talks:
        first_talk.setdefault(talk.week_id, talk.at)
    ordered = sorted(first_talk, key=lambda week_id: first_talk[week_id])
    return ordered[-WINDOW_WEEKS:]


def is_evening(at: datetime) -> bool:
    return at.astimezone(ZONE).hour in EVENING_HOURS


def _has_group(feeling_ids: Iterable[str], group: Group) -> bool:
    return any(feeling(item).group == group for item in feeling_ids)


def _share(talks: list[TalkFacts], predicate: TalkPredicate) -> float:
    if not talks:
        return 0.0
    return sum(1 for talk in talks if predicate(talk)) / len(talks)


def _band(halves: tuple[list[TalkFacts], list[TalkFacts]], predicate: TalkPredicate) -> Band:
    return Band(first=_share(halves[0], predicate), last=_share(halves[1], predicate))


def _top_labels(talks: Iterable[TalkFacts], group: Group | None, limit: int) -> str:
    """The feeling labels that appear in the most talks, most common first, ties in list order."""
    counts: Counter[str] = Counter()
    for talk in talks:
        counts.update(set(talk.feelings))
    ids = [item for item in counts if group is None or feeling(item).group == group]
    ids.sort(key=lambda item: (-counts[item], FEELING_ORDER[item]))
    return _join_hebrew([feeling(item).label for item in ids[:limit]])


def _join_hebrew(items: list[str]) -> str:
    """'a, b ו-c' style: commas, and the last one with ו fastened to it (וגעגוע)."""
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " ו" + items[-1]


def _groups(halves: tuple[list[TalkFacts], list[TalkFacts]]) -> tuple[GroupLine, ...]:
    """The virtue groups that appeared in the window: most talks first, at most MAX_GROUPS."""
    window = halves[0] + halves[1]
    appeared = {
        virtue_id: sum(1 for talk in window if _shows_group(talk, virtue_id))
        for virtue_id in VIRTUE_ORDER
    }
    shown = sorted(
        (virtue_id for virtue_id, count in appeared.items() if count > 0),
        key=lambda virtue_id: (-appeared[virtue_id], VIRTUE_ORDER[virtue_id]),
    )[:MAX_GROUPS]
    lines: list[GroupLine] = []
    for virtue_id in shown:
        item = virtue(virtue_id)
        band = _band(halves, lambda talk, v=virtue_id: _shows_group(talk, v))
        lines.append(
            GroupLine(id=item.id, label=item.label, description=item.description, band=band)
        )
    return tuple(lines)


def _shows_group(talk: TalkFacts, virtue_id: str) -> bool:
    return any(group_of(item) == virtue_id for item in talk.strengths)


def _last_talk(talk: TalkFacts, tasks: list[TaskFacts]) -> LastTalk:
    """The latest talk: its feelings, and the task agreed for its week (if any) with how it went."""
    labels = _join_hebrew([feeling(item).label for item in dict.fromkeys(talk.feelings)])
    task = next((item for item in tasks if item.week_id == talk.week_id), None)
    if task is None:
        return LastTalk(feelings=labels, task_text=None, task_result=None)
    return LastTalk(feelings=labels, task_text=task.text, task_result=TASK_RESULT[task.status])


def _helped_titles(talks: list[TalkFacts], titles: Mapping[int, str]) -> tuple[str, ...]:
    """The cards found helpful most often in the window (once per talk), with a known title."""
    counts: Counter[int] = Counter()
    for talk in talks:
        counts.update(set(talk.helped_cards))
    known = [card for card in counts if card in titles]
    known.sort(key=lambda card: -counts[card])
    return tuple(titles[card] for card in known[:MAX_HELPED])


def _latest_tip(talks: list[TalkFacts]) -> str | None:
    for talk in reversed(talks):
        if talk.user_tips:
            return talk.user_tips[0]
    return None


def _growth(
    talks: list[TalkFacts],
    tasks: list[TaskFacts],
    weeks: list[uuid.UUID],
    groups: tuple[GroupLine, ...],
) -> tuple[Growth, ...]:
    points = [
        _recurring_feeling(talks),
        _open_task(tasks, weeks),
        _least_changed_group(groups),
    ]
    return tuple(point for point in points if point is not None)[:MAX_GROWTH]


def _recurring_feeling(talks: list[TalkFacts]) -> Growth | None:
    """The hard feeling in the most talks, when it is in at least two talks and a third of them."""
    counts: Counter[str] = Counter()
    evening: Counter[str] = Counter()
    for talk in talks:
        for item in set(talk.feelings):
            if feeling(item).group == Group.HARD:
                counts[item] += 1
                evening[item] += int(is_evening(talk.at))
    if not counts:
        return None
    top = min(counts, key=lambda item: (-counts[item], FEELING_ORDER[item]))
    count = counts[top]
    if count < RECURRING_MIN_TALKS or count / len(talks) < RECURRING_SHARE:
        return None
    slots = {"growth_feeling": feeling(top).label}
    if evening[top] / count >= EVENING_SHARE:
        slots["when"] = EVENING_WORD
    return Growth(kind="feeling", slots=slots)


def _open_task(tasks: list[TaskFacts], weeks: list[uuid.UUID]) -> Growth | None:
    """The latest task of the window that is still open."""
    order = {week_id: index for index, week_id in enumerate(weeks)}
    open_tasks = [task for task in tasks if task.status == "open"]
    if not open_tasks:
        return None
    latest = max(open_tasks, key=lambda task: order[task.week_id])
    return Growth(kind="task", slots={"open_task": latest.text})


def _least_changed_group(groups: tuple[GroupLine, ...]) -> Growth | None:
    """The shown strength group whose share changed least between the two halves."""
    if not groups:
        return None
    least = min(groups, key=lambda line: abs(line.band.last - line.band.first))
    return Growth(kind="strength", slots={"growth_group": least.label})
