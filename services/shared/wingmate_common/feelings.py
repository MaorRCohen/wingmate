"""The closed list of feelings that Wingmate's services share.

Each feeling has a stable English id (what is stored), a Hebrew label (what a person reads) and a
group: hard, good, or unclear. The list is closed: an id that is not in it is an error, never a new
feeling. Add a feeling here, in code, and only with a person's decision.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class Group(StrEnum):
    HARD = "hard"
    GOOD = "good"
    UNCLEAR = "unclear"


@dataclass(frozen=True)
class Feeling:
    id: str
    label: str
    group: Group


FEELINGS: tuple[Feeling, ...] = (
    Feeling("sadness", "עצב", Group.HARD),
    Feeling("loneliness", "בדידות", Group.HARD),
    Feeling("anger", "כעס", Group.HARD),
    Feeling("fear_worry", "פחד ודאגה", Group.HARD),
    Feeling("shame", "בושה", Group.HARD),
    Feeling("guilt", "אשמה", Group.HARD),
    Feeling("emptiness", "ריקנות", Group.HARD),
    Feeling("longing", "געגוע", Group.HARD),
    Feeling("joy", "שמחה", Group.GOOD),
    Feeling("humor", "צחוק והומור", Group.GOOD),
    Feeling("relief", "הקלה", Group.GOOD),
    Feeling("hope", "תקווה", Group.GOOD),
    Feeling("calm", "רוגע", Group.GOOD),
    Feeling("pride", "גאווה", Group.GOOD),
    Feeling("closeness", "קרבה וחום", Group.GOOD),
    Feeling("unclear", "לא ברור", Group.UNCLEAR),
)

_BY_ID: dict[str, Feeling] = {item.id: item for item in FEELINGS}


def feeling(feeling_id: str) -> Feeling:
    """The feeling with this id. An id that is not in the closed list raises ValueError."""
    try:
        return _BY_ID[feeling_id]
    except KeyError:
        raise ValueError(f"unknown feeling id: {feeling_id!r}") from None


def is_mixed(feeling_ids: Iterable[str]) -> bool:
    """True when the ids include both a hard feeling and a good one. Unclear does not count."""
    groups = {feeling(feeling_id).group for feeling_id in feeling_ids}
    return Group.HARD in groups and Group.GOOD in groups
