"""The user-tips report, the parts that need no database: grouping, the three-users rule, the title
checks, the library verdict (the bands and the judge), and the table. Fakes only: no Bedrock, no
knowledge-service, no database. Synthetic data only.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

import pytest
from botocore.exceptions import ClientError, ConnectTimeoutError, ReadTimeoutError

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
LIBRARY_NAME = "Synthetic card"  # the card's title, as knowledge-service sends it
SIMILAR = 0.9
LEFT_TEXT = "tip on the left"
CENTER_TEXT = "tip in the middle"
RIGHT_TEXT = "tip on the right"
REASON_OK = "ok"
REASON_LONG = "too_long"
REASON_DIGITS = "digits"
REASON_COPIED = "copied_words"
REASON_EMPTY = "empty"
REASON_MAX_TOKENS = "max_tokens"
REASON_PARSE = "parse_error"
REASON_REFUSED = "refused"
REASON_TIMEOUT = "timeout"
REASON_INVALID = "invalid_answer"
REASON_NO_TITLE = "no_title"
SAME = "same"
RELATED = "related"
DIFFERENT = "different"
NEW_IDEA_LABEL = "רעיון חדש → לחפש מחקר"
ENDPOINT = "https://bedrock.test"  # a synthetic address for the timeout errors
COPIED_TITLE = "מפגש קבוע: מגיעה לקבוצה הזאת"  # copies three words in a row from a tip
DIGITS_TITLE = "קבוצה קבועה 3 פעמים בשבוע"
TOO_LONG_TITLE = GOOD_TITLE + " בלי"  # seven words
SUMMARY = "tips read: 3"
SECRET_ERROR = "the private tip text went into the prompt"  # an error message: never shown
HIGH_SCORE = 0.9  # a score in the high band: the library has the idea
MIDDLE_SCORE = 0.62  # a score in the judge's band
LOW_SCORE = 0.3  # a score in the low band: a new idea
END_TURN = "end_turn"
TOOL_USE = "tool_use"
MAX_TOKENS_STOP = "max_tokens"
REASONING_BLOCK = "reasoningContent"  # a content block type: a name, not a value


def tip(owner: int, similarity: float, text: str = TIP_TEXT) -> Any:
    """A tip whose vector has `similarity` with [1, 0], the vector of the first tip in a test."""
    return tips_report.Tip(
        owner=owner, text=text, vector=[similarity, math.sqrt(1 - similarity * similarity)]
    )


def tip_vec(owner: int, vector: list[float], text: str = TIP_TEXT) -> Any:
    return tips_report.Tip(owner=owner, text=text, vector=vector)


def group_of(*tips: Any) -> Any:
    return tips_report.Group(tips=list(tips))


def hit(card_id: int | None, score: float, title: str = LIBRARY_NAME) -> ResearchHit:
    return ResearchHit(
        id=1,
        card_id=card_id,
        title=title,
        url=None,
        evidence_level="high",
        chunk_text="Synthetic finding",
        score=score,
    )


def in_library_label(card: int) -> str:
    return f"כבר בספרייה (כרטיס {card}: {LIBRARY_NAME})"


def close_label(card: int) -> str:
    return f"קרוב לכרטיס {card}: {LIBRARY_NAME}, לבדוק"


def said(answer: str | None, failure: str = "") -> Any:
    """What the judge answered: one word from the list, or the failure code."""
    return tips_report.JudgeAnswer(answer=answer, failure=failure)


class FakeTitler:
    """Stands in for the Haiku title writer: one scripted answer, a title or none, and the reason
    code when there is no title."""

    def __init__(self, title: str | None, failure: str = REASON_EMPTY) -> None:
        self._answer = tips_report.TitleAnswer(title=title, failure=failure)
        self.calls: list[list[str]] = []

    def title(self, tip_texts: list[str]) -> Any:
        self.calls.append(list(tip_texts))
        return self._answer


class FakeJudge:
    """Stands in for the Haiku judge: answers with the scripted verdict, and records each call as
    (group title, card title). A test that reaches the judge without a scripted answer fails, so an
    unexpected judge call is never silent."""

    def __init__(self, answer: Any = None) -> None:
        self._answer = answer
        self.calls: list[tuple[str, str]] = []

    def verdict(self, group_title: str, card_title: str) -> Any:
        self.calls.append((group_title, card_title))
        assert self._answer is not None, "the judge was not expected to be asked"
        return self._answer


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


def tool_reply(tool: str, field: str, value: Any, stop: str = TOOL_USE) -> dict[str, Any]:
    """A Converse reply that calls the tool with the value in its field, as Haiku does when a tool
    is forced."""
    use = {"toolUseId": "synthetic-tool-1", "name": tool, "input": {field: value}}
    return {
        "output": {"message": {"role": "assistant", "content": [{"toolUse": use}]}},
        "stopReason": stop,
        "usage": {"inputTokens": 180, "outputTokens": 12, "totalTokens": 192},
    }


def title_reply(title: Any, stop: str = TOOL_USE) -> dict[str, Any]:
    return tool_reply(tips_report.TITLE_TOOL, tips_report.TITLE_FIELD, title, stop)


def verdict_reply(word: Any, stop: str = TOOL_USE) -> dict[str, Any]:
    return tool_reply(tips_report.VERDICT_TOOL, tips_report.VERDICT_FIELD, word, stop)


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


# The title reason: a code for why a usable title is refused, or "ok" when it is used.
# At most six words, no digit, no three words in a row copied from a tip.


@pytest.mark.parametrize(
    ("title", "tip_text", "reason"),
    [
        (GOOD_TITLE, TIP_TEXT, REASON_OK),
        (TOO_LONG_TITLE, TIP_TEXT, REASON_LONG),
        (DIGITS_TITLE, TIP_TEXT, REASON_DIGITS),
        (COPIED_TITLE, TIP_TEXT, REASON_COPIED),
        ("שייכות לקבוצה חדשה", "אני רוצה שייכות לקבוצה קבועה", REASON_OK),
        (COPIED_TITLE, "מגיעה לַקְּבוּצָה הַזֹּאת כל שבוע", REASON_COPIED),
    ],
)
def test_title_reason(title: str, tip_text: str, reason: str):
    assert tips_report.title_reason(title, [tip_text]) == reason


# The Haiku title call: no temperature, quotes removed, any failure is no title.


def test_the_title_call_sends_no_temperature():
    client = FakeBedrock(reply=title_reply(GOOD_TITLE))
    tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT])
    assert "temperature" not in json.dumps(client.calls[0])


def test_the_title_call_uses_the_chat_model():
    client = FakeBedrock(reply=title_reply(GOOD_TITLE))
    tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT])
    assert client.calls[0]["modelId"] == MODEL


def test_the_title_call_forces_the_title_tool():
    client = FakeBedrock(reply=title_reply(GOOD_TITLE))
    tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT])
    assert client.calls[0]["toolConfig"]["toolChoice"] == {"tool": {"name": tips_report.TITLE_TOOL}}


def test_the_title_call_sends_the_tips():
    client = FakeBedrock(reply=title_reply(GOOD_TITLE))
    tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT])
    sent = client.calls[0]["messages"][0]["content"][0]["text"]
    assert TIP_TEXT in sent


def test_the_title_call_has_room_for_a_hebrew_title():
    client = FakeBedrock(reply=title_reply(GOOD_TITLE))
    tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT])
    assert client.calls[0]["inferenceConfig"]["maxTokens"] >= 200


def test_the_title_is_read_without_its_quotes():
    client = FakeBedrock(reply=title_reply(f'"{GOOD_TITLE}"'))
    answer = tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT])
    assert answer.title == GOOD_TITLE


def test_a_failed_title_call_gives_no_title():
    client = FakeBedrock(error=RuntimeError("the model is down"))
    answer = tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT])
    assert answer.title is None


def test_an_unreadable_title_reply_gives_no_title():
    client = FakeBedrock(reply={})
    answer = tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT])
    assert answer.title is None


# The reply: a title, or why there is none. Checked in order: the shape, the stop reason, the tool
# call. The title is read from the tool's input, never from a text block.


def answer_for(reply: Any) -> Any:
    client = FakeBedrock(reply=reply)
    return tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT])


def stopped(text_: str, stop: str) -> dict[str, Any]:
    """A reply with text and no tool call."""
    return {"output": {"message": {"content": [{"text": text_}]}}, "stopReason": stop}


def without_text(stop: str) -> dict[str, Any]:
    """A reply whose only block is not text, such as a reasoning block."""
    return {"output": {"message": {"content": [{"reasoningContent": {}}]}}, "stopReason": stop}


def test_a_reply_with_a_title_has_no_failure():
    answer = answer_for(title_reply(GOOD_TITLE, END_TURN))
    assert (answer.title, answer.failure) == (GOOD_TITLE, "")


def test_the_title_is_read_from_the_tool_input_past_a_text_block():
    use = title_reply(GOOD_TITLE)["output"]["message"]["content"][0]
    reply = {"output": {"message": {"content": [{"text": OTHER_TIP_TEXT}, use]}}}
    assert answer_for(reply).title == GOOD_TITLE


def test_a_title_reply_with_text_and_no_tool_call_is_a_parse_error():
    assert answer_for(stopped(GOOD_TITLE, END_TURN)).failure == REASON_PARSE


def test_a_title_reply_that_calls_another_tool_is_a_parse_error():
    reply = tool_reply("some_other_tool", tips_report.TITLE_FIELD, GOOD_TITLE)
    assert answer_for(reply).failure == REASON_PARSE


def test_a_title_reply_with_two_tool_calls_is_a_parse_error():
    first = title_reply(GOOD_TITLE)["output"]["message"]["content"][0]
    reply = {"output": {"message": {"content": [first, first]}}, "stopReason": TOOL_USE}
    assert answer_for(reply).failure == REASON_PARSE


@pytest.mark.parametrize("value", [5, None, ["a", "list"]])
def test_a_title_that_is_not_text_is_a_parse_error(value: Any):
    assert answer_for(title_reply(value)).failure == REASON_PARSE


def test_a_reply_of_only_spaces_and_quotes_is_empty():
    assert answer_for(title_reply(' " ')).failure == REASON_EMPTY


def test_a_reply_with_no_tool_call_is_a_parse_error():
    assert answer_for(without_text(END_TURN)).failure == REASON_PARSE


def test_a_reply_cut_off_before_its_tool_call_is_max_tokens():
    assert answer_for(without_text(MAX_TOKENS_STOP)).failure == REASON_MAX_TOKENS


@pytest.mark.parametrize("stop", ["guardrail_intervened", "content_filtered"])
def test_a_stopped_reply_is_refused_even_with_a_title(stop: str):
    answer = answer_for(title_reply(GOOD_TITLE, stop))
    assert (answer.title, answer.failure) == (None, REASON_REFUSED)


@pytest.mark.parametrize("stop", ["malformed_model_output", "malformed_tool_use"])
def test_a_malformed_reply_is_a_parse_error(stop: str):
    assert answer_for(title_reply(GOOD_TITLE, stop)).failure == REASON_PARSE


@pytest.mark.parametrize("reply", [{}, {"output": {}}, None])
def test_a_reply_of_the_wrong_shape_is_a_parse_error(reply: Any):
    assert answer_for(reply).failure == REASON_PARSE


def failure_of_call(error: Exception) -> str:
    client = FakeBedrock(error=error)
    return tips_report.BedrockTitleWriter(client, model_id=MODEL).title([TIP_TEXT]).failure


@pytest.mark.parametrize(
    "error",
    [
        ReadTimeoutError(endpoint_url=ENDPOINT),
        ConnectTimeoutError(endpoint_url=ENDPOINT),
        TimeoutError(SECRET_ERROR),
    ],
)
def test_a_timeout_is_shown_as_a_timeout(error: Exception):
    assert failure_of_call(error) == REASON_TIMEOUT


# The failure of a title call, for the --demo diagnostics: the exception class and the AWS error
# code. Never the message, which can hold text.


def aws_error(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": SECRET_ERROR}}, "Converse")


def test_an_aws_error_shows_its_class_and_its_code():
    assert failure_of_call(aws_error("ValidationException")) == (
        "exception:ClientError/ValidationException"
    )


def test_an_aws_error_message_is_never_shown():
    assert SECRET_ERROR not in failure_of_call(aws_error("ValidationException"))


def test_an_error_without_an_aws_code_shows_only_its_class():
    failure = failure_of_call(RuntimeError(SECRET_ERROR))
    assert failure == "exception:RuntimeError"


def test_an_aws_code_with_odd_characters_is_not_shown():
    assert failure_of_call(aws_error("Bad code\nwith text")) == "exception:ClientError"


# The judge call: the two titles only, no temperature, one word from the list. Any failure, or an
# answer off the list, gives no answer.


def judge_for(reply: Any) -> Any:
    client = FakeBedrock(reply=reply)
    return tips_report.BedrockJudge(client, model_id=MODEL).verdict(GOOD_TITLE, LIBRARY_NAME)


# The judge's word is read from the tool's input and checked against the list in code.


def test_the_judge_call_sends_no_temperature():
    client = FakeBedrock(reply=verdict_reply(SAME))
    tips_report.BedrockJudge(client, model_id=MODEL).verdict(GOOD_TITLE, LIBRARY_NAME)
    assert "temperature" not in json.dumps(client.calls[0])


def test_the_judge_call_forces_the_verdict_tool():
    client = FakeBedrock(reply=verdict_reply(SAME))
    tips_report.BedrockJudge(client, model_id=MODEL).verdict(GOOD_TITLE, LIBRARY_NAME)
    assert client.calls[0]["toolConfig"]["toolChoice"] == {
        "tool": {"name": tips_report.VERDICT_TOOL}
    }


def test_the_judge_call_uses_the_chat_model():
    client = FakeBedrock(reply=verdict_reply(SAME))
    tips_report.BedrockJudge(client, model_id=MODEL).verdict(GOOD_TITLE, LIBRARY_NAME)
    assert client.calls[0]["modelId"] == MODEL


@pytest.mark.parametrize(
    ("said_text", "answer"),
    [
        (SAME, SAME),
        (RELATED, RELATED),
        (DIFFERENT, DIFFERENT),
        ("Same.", SAME),
        (' "different" ', DIFFERENT),
    ],
)
def test_a_judge_answer_from_the_list_is_used(said_text: str, answer: str):
    assert judge_for(verdict_reply(said_text)).answer == answer


@pytest.mark.parametrize(
    "said_text", ["maybe", "same, because the tips match", "כן", "same different"]
)
def test_a_judge_answer_off_the_list_is_invalid(said_text: str):
    verdict = judge_for(verdict_reply(said_text))
    assert (verdict.answer, verdict.failure) == (None, REASON_INVALID)


def test_a_judge_reply_with_no_tool_call_is_a_parse_error():
    assert judge_for(stopped(SAME, END_TURN)).failure == REASON_PARSE


def test_an_empty_judge_reply_is_empty():
    assert judge_for(verdict_reply(' " ')).failure == REASON_EMPTY


def test_a_judge_reply_cut_off_before_its_tool_call_is_max_tokens():
    assert judge_for(without_text(MAX_TOKENS_STOP)).failure == REASON_MAX_TOKENS


def test_a_refused_judge_reply_is_refused():
    verdict = judge_for(verdict_reply(SAME, "guardrail_intervened"))
    assert (verdict.answer, verdict.failure) == (None, REASON_REFUSED)


@pytest.mark.parametrize(
    ("error", "failure"),
    [
        (ReadTimeoutError(endpoint_url=ENDPOINT), REASON_TIMEOUT),
        (RuntimeError(SECRET_ERROR), "exception:RuntimeError"),
    ],
)
def test_a_judge_call_that_fails_gives_its_failure(error: Exception, failure: str):
    client = FakeBedrock(error=error)
    verdict = tips_report.BedrockJudge(client, model_id=MODEL).verdict(GOOD_TITLE, LIBRARY_NAME)
    assert (verdict.answer, verdict.failure) == (None, failure)


# The rows: the manual fallback, the title as the library query, and what the table shows.


def trio() -> Any:
    """Three users; the middle tip is the closest to the other two, so it is the medoid."""
    return group_of(
        tip_vec(1, [0.6, -0.8], text=LEFT_TEXT),
        tip_vec(2, [1.0, 0.0], text=CENTER_TEXT),
        tip_vec(3, [0.6, 0.8], text=RIGHT_TEXT),
    )


def copy_group() -> Any:
    """Like trio, but its left tip is TIP_TEXT, so a title can copy words from it."""
    return group_of(
        tip_vec(1, [0.6, -0.8], text=TIP_TEXT),
        tip_vec(2, [1.0, 0.0], text=CENTER_TEXT),
        tip_vec(3, [0.6, 0.8], text=RIGHT_TEXT),
    )


def same_tips() -> Any:
    return group_of(tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR))


def test_a_refused_title_reason_is_the_failure_of_the_call():
    titler = FakeTitler(None, failure="exception:ClientError/ValidationException")
    row = tips_report.build_row(1, same_tips(), titler, FakeKnowledge(), FakeJudge())
    assert row.reason == "exception:ClientError/ValidationException"


def test_a_refused_title_with_no_text_is_empty():
    row = tips_report.build_row(1, same_tips(), FakeTitler(None), FakeKnowledge(), FakeJudge())
    assert row.reason == REASON_EMPTY


def test_a_refused_title_gets_the_manual_label():
    group = group_of(tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR))
    row = tips_report.build_row(2, group, FakeTitler(DIGITS_TITLE), FakeKnowledge(), FakeJudge())
    assert row.title == "קבוצה 2 — לנסח ידנית"


def test_a_refused_title_is_marked_manual():
    group = group_of(tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR))
    row = tips_report.build_row(1, group, FakeTitler(DIGITS_TITLE), FakeKnowledge(), FakeJudge())
    assert row.status == "manual"


@pytest.mark.parametrize("title", [COPIED_TITLE, DIGITS_TITLE, TOO_LONG_TITLE])
def test_a_refused_title_is_searched_by_the_medoid_tip_never_the_title(title: str):
    knowledge = FakeKnowledge()
    tips_report.build_row(1, copy_group(), FakeTitler(title), knowledge, FakeJudge())
    assert [query for query, _, _ in knowledge.searches] == [CENTER_TEXT]


def test_a_title_that_failed_to_come_back_is_searched_by_the_medoid_tip():
    knowledge = FakeKnowledge()
    tips_report.build_row(1, trio(), FakeTitler(None), knowledge, FakeJudge())
    assert [query for query, _, _ in knowledge.searches] == [CENTER_TEXT]


def test_a_good_title_is_marked_ok():
    group = group_of(tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR))
    row = tips_report.build_row(1, group, FakeTitler(GOOD_TITLE), FakeKnowledge(), FakeJudge())
    assert row.status == "ok"


def test_a_good_title_is_the_only_library_query():
    knowledge = FakeKnowledge()
    tips_report.build_row(1, same_tips(), FakeTitler(GOOD_TITLE), knowledge, FakeJudge())
    assert [query for query, _, _ in knowledge.searches] == [GOOD_TITLE]


def test_each_group_gets_one_row_in_order():
    groups = [
        group_of(tip(1, 1.0), tip(2, SIMILAR), tip(3, SIMILAR)),
        group_of(tip(4, 1.0), tip(5, SIMILAR), tip(6, SIMILAR)),
    ]
    rows = tips_report.build_rows(groups, FakeTitler(None), FakeKnowledge(), FakeJudge())
    assert [row.title for row in rows] == [
        "קבוצה 1 — לנסח ידנית",
        "קבוצה 2 — לנסח ידנית",
    ]


def test_the_table_names_the_card_title_next_to_the_number():
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=4, score=HIGH_SCORE)]
    row = tips_report.build_row(1, same_tips(), FakeTitler(GOOD_TITLE), knowledge, FakeJudge())
    assert row.library == in_library_label(4)


def test_the_report_never_prints_tip_text():
    group = group_of(
        tip(1, 1.0, text=SECRET_TIP), tip(2, SIMILAR, text=SECRET_TIP), tip(3, SIMILAR)
    )
    rows = tips_report.build_rows([group], FakeTitler(GOOD_TITLE), FakeKnowledge(), FakeJudge())
    assert SECRET_TIP not in tips_report.render(rows, SUMMARY)


def test_the_medoid_is_the_tip_closest_to_the_rest():
    assert tips_report.medoid_text(trio().tips) == CENTER_TEXT


def test_a_refused_title_never_prints_the_medoid_tip():
    rows = tips_report.build_rows([trio()], FakeTitler(None), FakeKnowledge(), FakeJudge())
    assert CENTER_TEXT not in tips_report.render(rows, SUMMARY)


def test_a_refused_title_reports_its_reason():
    row = tips_report.build_row(
        1, same_tips(), FakeTitler(COPIED_TITLE), FakeKnowledge(), FakeJudge()
    )
    assert row.reason == REASON_COPIED


# The library verdict: the bands, then the judge in between.


@pytest.mark.parametrize("score", [HIGH_SCORE, 0.75])
def test_a_score_in_the_high_band_is_in_the_library_without_a_judge(score: float):
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=4, score=score)]
    judge = FakeJudge()
    row = tips_report.build_row(1, same_tips(), FakeTitler(GOOD_TITLE), knowledge, judge)
    assert (row.library, judge.calls) == (in_library_label(4), [])


@pytest.mark.parametrize("score", [LOW_SCORE, 0.499])
def test_a_score_in_the_low_band_is_a_new_idea_without_a_judge(score: float):
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=4, score=score)]
    judge = FakeJudge()
    row = tips_report.build_row(1, same_tips(), FakeTitler(GOOD_TITLE), knowledge, judge)
    assert (row.library, judge.calls) == (NEW_IDEA_LABEL, [])


def test_a_score_on_the_low_band_edge_is_judged():
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=4, score=0.50)]
    judge = FakeJudge(said(DIFFERENT))
    tips_report.build_row(1, same_tips(), FakeTitler(GOOD_TITLE), knowledge, judge)
    assert judge.calls == [(GOOD_TITLE, LIBRARY_NAME)]


@pytest.mark.parametrize(
    ("answer", "label"),
    [
        (said(SAME), in_library_label(4)),
        (said(DIFFERENT), NEW_IDEA_LABEL),
        (said(RELATED), close_label(4)),
        (said(None, REASON_INVALID), close_label(4)),
        (said(None, REASON_TIMEOUT), close_label(4)),
    ],
)
def test_the_judge_decides_a_score_in_the_middle_band(answer: Any, label: str):
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=4, score=MIDDLE_SCORE)]
    row = tips_report.build_row(
        1, same_tips(), FakeTitler(GOOD_TITLE), knowledge, FakeJudge(answer)
    )
    assert row.library == label


def test_the_judge_compares_the_group_title_with_the_card_title():
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=4, score=MIDDLE_SCORE)]
    judge = FakeJudge(said(RELATED))
    tips_report.build_row(1, same_tips(), FakeTitler(GOOD_TITLE), knowledge, judge)
    assert judge.calls == [(GOOD_TITLE, LIBRARY_NAME)]


def test_a_group_with_no_usable_title_is_not_judged_and_is_close():
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=4, score=MIDDLE_SCORE)]
    judge = FakeJudge()
    row = tips_report.build_row(1, trio(), FakeTitler(None), knowledge, judge)
    assert (row.library, judge.calls, row.check.judge) == (
        close_label(4),
        [],
        REASON_NO_TITLE,
    )


def test_a_refused_title_still_names_its_library_card():
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=4, score=HIGH_SCORE)]
    row = tips_report.build_row(1, trio(), FakeTitler(None), knowledge, FakeJudge())
    assert row.library == in_library_label(4)


def test_a_close_hit_without_a_card_is_not_a_library_match():
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=None, score=0.9)]
    row = tips_report.build_row(1, same_tips(), FakeTitler(GOOD_TITLE), knowledge, FakeJudge())
    assert row.library == NEW_IDEA_LABEL


def test_an_unreachable_library_is_shown_as_not_checked():
    knowledge = FakeKnowledge()
    knowledge.fail_search(KnowledgeUnavailable("knowledge-service is down"))
    row = tips_report.build_row(1, same_tips(), FakeTitler(GOOD_TITLE), knowledge, FakeJudge())
    assert row.library == "לא נבדק"


def test_the_judge_is_sent_the_two_titles_and_no_tip():
    client = FakeBedrock(reply=verdict_reply(SAME))
    group = group_of(
        tip(1, 1.0, text=SECRET_TIP), tip(2, SIMILAR, text=OTHER_TIP_TEXT), tip(3, SIMILAR)
    )
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=4, score=MIDDLE_SCORE)]
    judge = tips_report.BedrockJudge(client, model_id=MODEL)
    tips_report.build_row(1, group, FakeTitler(GOOD_TITLE), knowledge, judge)
    sent = json.dumps(client.calls, ensure_ascii=False)
    assert len(client.calls) == 1
    assert GOOD_TITLE in sent
    assert LIBRARY_NAME in sent
    assert not any(text in sent for text in (SECRET_TIP, OTHER_TIP_TEXT, TIP_TEXT))


# The similarity numbers, for the demo only. Hand-derived values: cosines of the vectors below.


def test_within_similarities_are_the_cosine_of_each_pair():
    tips = [tip_vec(1, [3.0, 0.0]), tip_vec(2, [3.0, 4.0])]
    assert tips_report.within_similarities(tips) == pytest.approx([0.6])


def test_across_similarities_pair_each_tip_with_each_tip_of_the_other_group():
    first = [tip_vec(1, [1.0, 0.0])]
    second = [tip_vec(2, [0.0, 1.0]), tip_vec(3, [3.0, 4.0])]
    assert sorted(tips_report.across_similarities(first, second)) == pytest.approx([0.0, 0.6])


def test_a_spread_gives_the_low_median_and_high():
    assert tips_report.spread([0.2, 0.9, 0.5]) == tips_report.Spread(low=0.2, median=0.5, high=0.9)


def test_a_spread_of_no_values_is_none():
    assert tips_report.spread([]) is None


def test_the_suggested_threshold_is_the_midpoint_of_the_two_sides():
    assert tips_report.suggest_threshold(0.5, 0.8) == pytest.approx(0.65)


def test_no_threshold_is_suggested_without_both_sides():
    assert tips_report.suggest_threshold(None, 0.8) is None


def seeded_texts(group: str | None) -> list[str]:
    """The demo's tip texts of one seeded group; None is the one user who repeats a tip."""
    return [
        text
        for number, text in tips_report.DEMO_TIPS
        if tips_report.SEEDED_GROUP_OF_USER.get(number) == group
    ]


def seeded_tips(group: str | None, vectors: list[list[float]]) -> list[Any]:
    texts = seeded_texts(group)
    return [
        tip_vec(owner, vector, text=text)
        for owner, (vector, text) in enumerate(zip(vectors, texts, strict=False), start=1)
    ]


def test_the_demo_stats_read_only_the_seeded_groups():
    tips = (
        seeded_tips(tips_report.GROUP_A, [[1.0, 0.0], [0.6, 0.8], [1.0, 0.0], [0.6, 0.8]])
        + seeded_tips(tips_report.GROUP_B, [[0.0, 1.0], [0.0, 1.0], [0.0, 1.0]])
        + seeded_tips(None, [[-1.0, 0.0]])
    )
    assert tips_report.demo_stats(tips).suggested == pytest.approx(0.7)


def test_a_seeded_group_with_one_tip_has_no_spread():
    stats = tips_report.demo_stats(seeded_tips(tips_report.GROUP_A, [[1.0, 0.0]]))
    assert stats.within[tips_report.GROUP_A] is None


# The demo diagnostics: reason codes, bands, judge answers and similarity numbers. Never tip text,
# never a card title.


def test_the_demo_diagnostics_give_the_title_reason_of_each_group():
    rows = tips_report.build_rows(
        [same_tips()], FakeTitler(COPIED_TITLE), FakeKnowledge(), FakeJudge()
    )
    assert REASON_COPIED in tips_report.demo_diagnostics(rows, [])


def test_the_demo_diagnostics_print_no_tip_text():
    tips = seeded_tips(tips_report.GROUP_A, [[1.0, 0.0], [0.6, 0.8], [1.0, 0.0], [0.6, 0.8]])
    rows = tips_report.build_rows([trio()], FakeTitler(None), FakeKnowledge(), FakeJudge())
    output = tips_report.demo_diagnostics(rows, tips)
    assert not any(text in output for text in (seeded_texts(tips_report.GROUP_A)[0], CENTER_TEXT))


def test_without_demo_the_report_has_no_diagnostics():
    rows = tips_report.build_rows(
        [same_tips()], FakeTitler(COPIED_TITLE), FakeKnowledge(), FakeJudge()
    )
    output = tips_report.compose_report(rows, SUMMARY, [], demo=False)
    assert REASON_COPIED not in output


def test_the_demo_report_adds_the_diagnostics():
    rows = tips_report.build_rows(
        [same_tips()], FakeTitler(COPIED_TITLE), FakeKnowledge(), FakeJudge()
    )
    output = tips_report.compose_report(rows, SUMMARY, [], demo=True)
    assert REASON_COPIED in output


def test_the_demo_diagnostics_give_the_band_and_score_of_a_high_match():
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=25, score=0.8)]
    rows = tips_report.build_rows([same_tips()], FakeTitler(GOOD_TITLE), knowledge, FakeJudge())
    output = tips_report.demo_diagnostics(rows, [])
    assert (
        "library check, group 1 (title): best card 25, score 0.800, band high, judge not asked"
        in output
    )


def test_the_demo_diagnostics_give_the_judge_answer_in_the_middle_band():
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=25, score=MIDDLE_SCORE)]
    judge = FakeJudge(said(RELATED))
    rows = tips_report.build_rows([same_tips()], FakeTitler(GOOD_TITLE), knowledge, judge)
    output = tips_report.demo_diagnostics(rows, [])
    assert (
        "library check, group 1 (title): best card 25, score 0.620, band middle, judge related"
        in output
    )


def test_the_demo_diagnostics_give_the_failure_code_of_a_judge_that_was_not_asked():
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=25, score=0.523)]
    rows = tips_report.build_rows([trio()], FakeTitler(None), knowledge, FakeJudge())
    output = tips_report.demo_diagnostics(rows, [])
    assert (
        "library check, group 1 (medoid tip): best card 25, score 0.523, band middle, "
        "judge no_title" in output
    )


def test_the_demo_diagnostics_give_an_answer_off_the_list_as_invalid():
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=25, score=MIDDLE_SCORE)]
    judge = FakeJudge(said(None, REASON_INVALID))
    rows = tips_report.build_rows([same_tips()], FakeTitler(GOOD_TITLE), knowledge, judge)
    assert "judge invalid_answer" in tips_report.demo_diagnostics(rows, [])


def test_the_demo_diagnostics_state_the_library_bands():
    output = tips_report.demo_diagnostics([], [])
    assert (
        "library bands: new idea below 0.500, in the library at or above 0.750, judged in between"
        in output
    )


def test_an_unreachable_library_is_shown_in_the_diagnostics():
    knowledge = FakeKnowledge()
    knowledge.fail_search(KnowledgeUnavailable("knowledge-service is down"))
    rows = tips_report.build_rows([same_tips()], FakeTitler(GOOD_TITLE), knowledge, FakeJudge())
    output = tips_report.demo_diagnostics(rows, [])
    assert "library check, group 1 (title): library not reached" in output


def test_the_demo_diagnostics_never_print_the_card_title():
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=25, score=MIDDLE_SCORE)]
    rows = tips_report.build_rows(
        [same_tips()], FakeTitler(GOOD_TITLE), knowledge, FakeJudge(said(RELATED))
    )
    assert LIBRARY_NAME not in tips_report.demo_diagnostics(rows, [])
    assert LIBRARY_NAME in tips_report.render(rows, SUMMARY)


def test_without_demo_the_report_has_no_library_bands_or_scores():
    knowledge = FakeKnowledge()
    knowledge.research = [hit(card_id=25, score=HIGH_SCORE)]
    rows = tips_report.build_rows([same_tips()], FakeTitler(GOOD_TITLE), knowledge, FakeJudge())
    output = tips_report.compose_report(rows, SUMMARY, [], demo=False)
    assert "band" not in output
    assert "best card" not in output


# The title call's reply shape in the --demo diagnostics: the content block types and the output
# tokens. Names and a number only, never the text.


def row_for(reply: Any) -> Any:
    """The row of the one group the report would show, with the title call answering `reply`."""
    titler = tips_report.BedrockTitleWriter(FakeBedrock(reply=reply), model_id=MODEL)
    return tips_report.build_row(1, same_tips(), titler, FakeKnowledge(), FakeJudge())


def test_the_demo_diagnostics_show_the_block_types_and_output_tokens():
    reply = {
        "output": {"message": {"content": [{REASONING_BLOCK: {}}]}},
        "stopReason": MAX_TOKENS_STOP,
        "usage": {"outputTokens": 200},
    }
    line = (
        "title reason, group 1: max_tokens (content blocks: reasoningContent, output tokens: 200)"
    )
    assert line in tips_report.demo_diagnostics([row_for(reply)], [])


def test_a_good_title_shows_its_tool_block_in_the_diagnostics():
    line = "title reason, group 1: ok (content blocks: toolUse, output tokens: 12)"
    assert line in tips_report.demo_diagnostics([row_for(title_reply(GOOD_TITLE))], [])


def test_the_demo_diagnostics_never_print_the_reply_text():
    reply = {
        "output": {"message": {"content": [{"text": SECRET_TIP}, {REASONING_BLOCK: {}}]}},
        "stopReason": END_TURN,
        "usage": {"outputTokens": 9},
    }
    assert SECRET_TIP not in tips_report.demo_diagnostics([row_for(reply)], [])


def test_a_title_call_that_raises_shows_no_reply_in_the_diagnostics():
    titler = tips_report.BedrockTitleWriter(
        FakeBedrock(error=RuntimeError(SECRET_ERROR)), model_id=MODEL
    )
    row = tips_report.build_row(1, same_tips(), titler, FakeKnowledge(), FakeJudge())
    line = "title reason, group 1: exception:RuntimeError (no reply)"
    assert line in tips_report.demo_diagnostics([row], [])


def test_without_demo_the_report_has_no_reply_shape():
    rows = [row_for(title_reply(GOOD_TITLE))]
    assert "output tokens" not in tips_report.compose_report(rows, SUMMARY, [], demo=False)
