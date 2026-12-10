"""The user-tips report, the parts that need no database: grouping, the three-users rule, the title
checks, the library label, the Bedrock title call, and the table. Fakes only: no Bedrock, no
knowledge-service, no database. Synthetic data only.
"""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path
from typing import Any

import pytest

from app.knowledge_client import KnowledgeUnavailable, ResearchHit
from fakes import FakeKnowledge

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "user_tips_report.py"

spec = importlib.util.spec_from_file_location("user_tips_report", SCRIPT)
tips_report = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = tips_report  # a dataclass looks its module up by name
spec.loader.exec_module(tips_report)

MODEL = "us.anthropic.claude-haiku-5-5"
TIP_TEXT = "כל שבוע מגיעה לקבוצה הזאת בשבילי"
OTHER_TIP_TEXT = "כל ערב אני לבד מול הטלוויזיה"
SECRET_TIP = "הסיפור הפרטי של נועה על הבדידות"
GOOD_TITLE = "קבוצה קבועה שמחזיקה אותי מדי שבוע"
LIBRARY_NAME = "Synthetic card"
SIMILAR = 0.9


def tip(owner: int, similarity: float, text: str = TIP_TEXT) -> Any:
    """A tip whose vector has `similarity` with [1, 0], the vector of the first tip in a test."""
    return tips_report.Tip(
        owner=owner, text=text, vector=[similarity, math.sqrt(1 - similarity * similarity)]
    )


def tip_vec(owner: int, vector: list[float]) -> Any:
    return tips_report.Tip(owner=owner, text=TIP_TEXT, vector=vector)


def group_of(*tips: Any) -> Any:
    return tips_report.Group(tips=list(tips))


def hit(card_id: int | None, score: float) -> ResearchHit:
    return ResearchHit(
        id=1,
        card_id=card_id,
        title=LIBRARY_NAME,
        url=None,
        evidence_level="high",
        chunk_text="Synthetic finding",
        score=score,
    )


class FakeTitler:
    """Stands in for the Haiku title writer: one scripted title, or none when the call fails."""

    def __init__(self, title: str | None) -> None:
        self._title = title
        self.calls: list[list[str]] = []

    def title(self, tip_texts: list[str]) -> str | None:
        self.calls.append(list(tip_texts))
        return self._title


class FakeBedrock:
    """Stands in for the Bedrock runtime client: records each converse call, answers or raises."""

    def __init__(self, reply: Any = None, error: Exception | None = None) -> None:
        self._reply = reply
        self._error = error
        self.calls: list[dict[str, Any]] = []

    def converse(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return self._reply


def reply_with(text: str) -> dict[str, Any]:
    return {"output": {"message": {"content": [{"text": text}]}}}


# Grouping: the similarity threshold and the three-different-users rule.


def test_one_user_repeating_a_tip_makes_no_group():
    found = tips_report.kept_groups(
        [tip(1, 1.0), tip(1, SIMILAR), tip(1, SIMILAR)], tips_report.TIP_SIMILARITY
    )
    assert found == []


def test_three_different_users_saying_the_same_thing_make_a_group():
    found = tips_report.kept_groups(
        [tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR)], tips_report.TIP_SIMILARITY
    )
    assert len(found) == 1


def test_two_users_are_not_enough_for_a_group():
    found = tips_report.kept_groups(
        [tip(1, 1.0), tip(2, SIMILAR), tip(1, SIMILAR)], tips_report.TIP_SIMILARITY
    )
    assert found == []


def test_a_group_counts_each_user_once():
    assert group_of(tip(1, 1.0), tip(1, SIMILAR), tip(2, SIMILAR)).users == 2


def test_tips_close_to_the_first_tip_share_a_group():
    groups = tips_report.group_tips([tip(1, 1.0), tip(2, SIMILAR)], tips_report.TIP_SIMILARITY)
    assert len(groups) == 1


def test_tips_far_from_the_first_tip_start_their_own_group():
    groups = tips_report.group_tips([tip(1, 1.0), tip(2, 0.2)], tips_report.TIP_SIMILARITY)
    assert len(groups) == 2


def test_bigger_groups_come_first():
    big = [tip_vec(owner, [1.0, 0.0]) for owner in range(1, 7)]
    small = [tip_vec(owner, [0.0, 1.0]) for owner in range(7, 10)]
    found = tips_report.kept_groups(big + small, tips_report.TIP_SIMILARITY)
    assert [group.users for group in found] == [6, 3]


# The range of users shown for a group.


@pytest.mark.parametrize(
    ("users", "label"),
    [(3, "3–5"), (5, "3–5"), (6, "6–10"), (10, "6–10"), (11, "10+")],
)
def test_users_are_shown_as_a_range(users: int, label: str):
    assert tips_report.users_range(users) == label


# The title checks: at most six words, no digit, and no three words in a row copied from a tip.


def test_a_title_of_six_words_is_accepted():
    assert tips_report.is_valid_title(GOOD_TITLE, [TIP_TEXT])


def test_a_title_of_seven_words_is_refused():
    assert not tips_report.is_valid_title(GOOD_TITLE + " בלי", [TIP_TEXT])


def test_a_title_with_a_digit_is_refused():
    assert not tips_report.is_valid_title("קבוצה קבועה 3 פעמים בשבוע", [TIP_TEXT])


def test_three_words_in_a_row_copied_from_a_tip_are_refused():
    assert not tips_report.is_valid_title("מפגש קבוע: מגיעה לקבוצה הזאת", [TIP_TEXT])


def test_two_words_copied_from_a_tip_are_accepted():
    tip_text = "אני רוצה שייכות לקבוצה קבועה"
    assert tips_report.is_valid_title("שייכות לקבוצה חדשה", [tip_text])


def test_niqqud_does_not_hide_a_copied_phrase():
    niqqud_tip = "מגיעה לַקְּבוּצָה הַזֹּאת כל שבוע"
    assert not tips_report.is_valid_title("מפגש קבוע: מגיעה לקבוצה הזאת", [niqqud_tip])


def test_an_empty_title_is_refused():
    assert not tips_report.is_valid_title("   ", [TIP_TEXT])


# The Haiku title call: no temperature, quotes removed, any failure is no title.


def test_the_title_call_sends_no_temperature():
    client = FakeBedrock(reply=reply_with(GOOD_TITLE))
    tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT])
    assert "temperature" not in client.calls[0]["inferenceConfig"]


def test_the_title_call_uses_the_chat_model():
    client = FakeBedrock(reply=reply_with(GOOD_TITLE))
    tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT])
    assert client.calls[0]["modelId"] == MODEL


def test_the_title_call_sends_the_tips():
    client = FakeBedrock(reply=reply_with(GOOD_TITLE))
    tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT])
    sent = client.calls[0]["messages"][0]["content"][0]["text"]
    assert TIP_TEXT in sent


def test_the_title_is_read_without_its_quotes():
    client = FakeBedrock(reply=reply_with(f'"{GOOD_TITLE}"'))
    assert tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT]) == GOOD_TITLE


def test_a_failed_title_call_gives_no_title():
    client = FakeBedrock(error=RuntimeError("the model is down"))
    assert tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT]) is None


def test_an_unreadable_title_reply_gives_no_title():
    client = FakeBedrock(reply={})
    assert tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT]) is None


# The rows: the manual fallback, the library label, and what the table shows.


def test_a_refused_title_gets_the_manual_label():
    group = group_of(tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR))
    row = tips_report.build_row(2, group, FakeTitler("קבוצה 3 פעמים"), FakeKnowledge(), 0.5)
    assert row.title == "קבוצה 2 — לנסח ידנית"


def test_a_refused_title_is_marked_manual():
    group = group_of(tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR))
    row = tips_report.build_row(1, group, FakeTitler("קבוצה 3 פעמים"), FakeKnowledge(), 0.5)
    assert row.status == "manual"


def test_a_refused_title_is_not_searched_in_the_library():
    knowledge = FakeKnowledge()
    group = group_of(tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR))
    tips_report.build_row(1, group, FakeTitler(None), knowledge, 0.5)
    assert knowledge.searches == []


def test_a_good_title_is_marked_ok():
    group = group_of(tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR))
    row = tips_report.build_row(1, group, FakeTitler(GOOD_TITLE), FakeKnowledge(), 0.5)
    assert row.status == "ok"


def test_a_good_title_is_searched_in_the_library_as_written():
    knowledge = FakeKnowledge()
    group = group_of(tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR))
    tips_report.build_row(1, group, FakeTitler(GOOD_TITLE), knowledge, 0.5)
    assert knowledge.searches[0][0] == GOOD_TITLE


def test_a_title_the_library_matches_names_its_card():
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=4, score=0.62)]
    group = group_of(tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR))
    row = tips_report.build_row(1, group, FakeTitler(GOOD_TITLE), knowledge, 0.5)
    assert row.library == "כבר בספרייה (כרטיס 4)"


def test_a_title_below_the_library_threshold_is_a_new_idea():
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=4, score=0.41)]
    group = group_of(tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR))
    row = tips_report.build_row(1, group, FakeTitler(GOOD_TITLE), knowledge, 0.5)
    assert row.library == "רעיון חדש → לחפש מחקר"


def test_a_close_hit_without_a_card_is_not_a_library_match():
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=None, score=0.9)]
    group = group_of(tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR))
    row = tips_report.build_row(1, group, FakeTitler(GOOD_TITLE), knowledge, 0.5)
    assert row.library == "רעיון חדש → לחפש מחקר"


def test_an_unreachable_library_is_shown_as_not_checked():
    knowledge = FakeKnowledge()
    knowledge.fail_search(KnowledgeUnavailable("knowledge-service is down"))
    group = group_of(tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR))
    row = tips_report.build_row(1, group, FakeTitler(GOOD_TITLE), knowledge, 0.5)
    assert row.library == "לא נבדק"


def test_the_report_never_prints_tip_text():
    group = group_of(
        tip(1, 1.0, text=SECRET_TIP), tip(2, SIMILAR, text=SECRET_TIP), tip(3, SIMILAR)
    )
    rows = tips_report.build_rows([group], FakeTitler(GOOD_TITLE), FakeKnowledge(), 0.5)
    assert SECRET_TIP not in tips_report.render(rows, "tips read: 3")


def test_each_group_gets_one_row_in_order():
    groups = [
        group_of(tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR)),
        group_of(tip(4, 1.0), tip(5, SIMILAR), tip(6, SIMILAR)),
    ]
    rows = tips_report.build_rows(groups, FakeTitler(None), FakeKnowledge(), 0.5)
    assert [row.title for row in rows] == [
        "קבוצה 1 — לנסח ידנית",
        "קבוצה 2 — לנסח ידנית",
    ]
