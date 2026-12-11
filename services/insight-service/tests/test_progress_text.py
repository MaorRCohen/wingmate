"""The progress texts: the plan's slots, the check, the fallback and the tool call (synthetic)."""

import pytest
from fakes import FakeTextModel

from app.progress_report import TaskFacts, build_report
from app.progress_text import (
    REASON_BAD_SHAPE,
    REASON_BRACE,
    REASON_CALL_FAILED,
    REASON_DIGIT,
    REASON_EMPTY_OR_TOO_LONG,
    REASON_KEYS_MISMATCH,
    REASON_MAX_TOKENS,
    REASON_NO_MODEL,
    REASON_OK,
    REASON_SLOT_COUNT,
    REASON_UNKNOWN_SLOT,
    BedrockTextModel,
    Plan,
    ProgressTextError,
    check,
    check_reason,
    compose,
    fallback,
    fill,
    plan_for,
)
from progress_builders import NO_TITLES, WEEKS, four_weeks


def full_report():
    tasks = [TaskFacts(WEEKS[3], "לדבר עם חברה מהצבא", "done")]
    titles = {7: "כתיבה לפני השינה"}
    return build_report(four_weeks(), tasks, titles)


def plan_of_full_report() -> Plan:
    return plan_for(full_report())


def test_the_plan_has_the_summary_and_last_talk_and_the_sections_with_data():
    plan = plan_of_full_report()

    assert set(plan.keys) == {"summary", "last_talk", "strengths", "helped", "growth_1", "growth_2"}
    assert plan.keys["summary"] == ("talks", "first_feelings", "last_feelings")
    assert plan.keys["last_talk"] == ("talk_feelings", "task_text", "task_result")


def test_every_value_the_plan_names_is_a_slot_value():
    plan = plan_of_full_report()

    assert plan.required() <= set(plan.values)
    assert plan.values["talks"] == "4"
    assert plan.values["task_text"] == "לדבר עם חברה מהצבא"
    assert plan.values["card_1"] == "כתיבה לפני השינה"


def test_the_tip_is_quoted_in_hebrew_quotes():
    report = build_report(four_weeks(), [], NO_TITLES)

    assert plan_for(report).values["tip"] == "״walks at night״"


def test_the_fallback_uses_exactly_the_plans_slots_and_passes_the_check():
    plan = plan_of_full_report()

    texts = fallback(plan)

    assert check(texts, plan)


def test_the_fallback_passes_for_a_report_with_no_strengths_or_helped_cards():
    report = build_report(four_weeks(), [], NO_TITLES)
    plan = plan_for(report)

    assert check(fallback(plan), plan)
    assert "strengths" in plan.keys  # the four weeks show courage and hope


def test_a_text_that_uses_every_slot_once_passes():
    plan = plan_of_full_report()
    texts = fallback(plan)

    assert check(texts, plan)


@pytest.mark.parametrize(
    "bad_change",
    [
        "a slot the plan does not have",
        "a digit",
        "a missing slot",
        "a repeated slot",
        "a stray brace",
        "an extra key",
        "an empty text",
    ],
)
def test_the_check_refuses_each_kind_of_bad_answer(bad_change):
    plan = plan_of_full_report()
    texts = dict(fallback(plan))
    if bad_change == "a slot the plan does not have":
        texts["summary"] += " {unknown_slot}"
    elif bad_change == "a digit":
        texts["summary"] += " 3"
    elif bad_change == "a missing slot":
        texts["summary"] = texts["summary"].replace("{talks}", "")
    elif bad_change == "a repeated slot":
        texts["summary"] += " {talks}"
    elif bad_change == "a stray brace":
        texts["summary"] += " }"
    elif bad_change == "an extra key":
        texts["extra"] = "x"
    else:
        texts["summary"] = "   "

    assert check(texts, plan) is False


def test_a_text_over_the_length_limit_fails_the_check():
    plan = plan_of_full_report()
    texts = dict(fallback(plan))
    texts["summary"] = "א" * 600 + " {talks} {first_feelings} {last_feelings}"

    assert check(texts, plan) is False


def test_fill_puts_each_value_in_its_slot_and_leaves_unknown_slots():
    assert fill("{a} ו{b} {c}", {"a": "x", "b": "y"}) == "x וy {c}"
    assert fill("בשיחה {talk_feelings}", {"talk_feelings": "בדידות"}) == "בשיחה בדידות"


def test_a_value_with_braces_is_not_filled_again():
    assert fill("{a}", {"a": "{b}", "b": "x"}) == "{b}"


def test_compose_uses_the_model_when_its_text_passes():
    plan = plan_of_full_report()
    model = FakeTextModel()
    model.answer = dict(fallback(plan))

    result = compose(plan, model)

    assert result.passed is True
    assert result.texts == model.answer
    assert model.calls[0][1] == tuple(plan.keys)


def test_compose_falls_back_when_the_model_text_fails_the_check():
    plan = plan_of_full_report()
    model = FakeTextModel()
    model.answer = {key: "בלי אף slot" for key in plan.keys}

    result = compose(plan, model)

    assert result.passed is False
    assert check(result.texts, plan)


def test_compose_falls_back_when_the_model_call_fails():
    plan = plan_of_full_report()
    model = FakeTextModel()
    model.error = ProgressTextError("synthetic failure")

    result = compose(plan, model)

    assert result.passed is False
    assert check(result.texts, plan)


def test_compose_without_a_model_uses_the_fallback():
    plan = plan_of_full_report()

    result = compose(plan, None)

    assert result.passed is False


class FakeClient:
    def __init__(self, reply=None, error=None):
        self.reply = reply
        self.error = error
        self.calls = []

    def converse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.reply


def tool_reply(texts: dict) -> dict:
    return {
        "output": {
            "message": {"content": [{"toolUse": {"name": "record_progress_texts", "input": texts}}]}
        }
    }


def test_the_bedrock_model_asks_for_one_forced_tool_with_the_plans_keys():
    plan = plan_of_full_report()
    client = FakeClient(reply=tool_reply(fallback(plan)))
    model = BedrockTextModel(client, model_id="us.anthropic.claude-haiku-5-5")

    answer = model.write("prompt", tuple(plan.keys))

    assert answer == fallback(plan)
    call = client.calls[0]
    assert call["modelId"] == "us.anthropic.claude-haiku-5-5"
    assert call["toolConfig"]["toolChoice"] == {"tool": {"name": "record_progress_texts"}}
    assert set(
        call["toolConfig"]["tools"][0]["toolSpec"]["inputSchema"]["json"]["properties"]
    ) == set(plan.keys)
    assert "temperature" not in str(call)


def test_a_failed_call_is_a_progress_text_error():
    model = BedrockTextModel(FakeClient(error=RuntimeError("synthetic")), model_id="m")

    with pytest.raises(ProgressTextError):
        model.write("prompt", ("summary",))


def test_an_answer_without_the_tool_is_a_progress_text_error():
    model = BedrockTextModel(
        FakeClient(reply={"output": {"message": {"content": []}}}), model_id="m"
    )

    with pytest.raises(ProgressTextError):
        model.write("prompt", ("summary",))


def test_the_prompt_lists_each_text_and_what_each_slot_stands_for():
    from app.progress_text import prompt_for

    prompt = prompt_for(plan_of_full_report())

    assert "- summary: uses {talks}, {first_feelings}, {last_feelings}" in prompt
    assert "{talks}: how many talks" in prompt


def _changed(plan: Plan, change) -> dict[str, str]:
    texts = dict(fallback(plan))
    change(texts)
    return texts


LONG_SUMMARY = "א" * 600 + " {talks} {first_feelings} {last_feelings}"


def _summary_plus(suffix: str):
    return lambda texts: texts.update(summary=texts["summary"] + suffix)


def _summary_minus(part: str):
    return lambda texts: texts.update(summary=texts["summary"].replace(part, ""))


CHECK_FAILURES = [
    (lambda texts: texts.update(extra="x"), REASON_KEYS_MISMATCH),
    (lambda texts: texts.update(summary="   "), REASON_EMPTY_OR_TOO_LONG),
    (lambda texts: texts.update(summary=LONG_SUMMARY), REASON_EMPTY_OR_TOO_LONG),
    (_summary_plus(" 3"), REASON_DIGIT),
    (_summary_plus(" }"), REASON_BRACE),
    (_summary_plus(" {unknown_slot}"), REASON_UNKNOWN_SLOT),
    (_summary_minus("{talks}"), REASON_SLOT_COUNT),
    (_summary_plus(" {talks}"), REASON_SLOT_COUNT),
]


@pytest.mark.parametrize(("change", "reason"), CHECK_FAILURES)
def test_a_failed_check_names_its_reason(change, reason):
    plan = plan_of_full_report()

    assert check_reason(_changed(plan, change), plan) == reason


def test_a_text_that_passes_the_check_has_the_ok_reason():
    plan = plan_of_full_report()

    assert check_reason(fallback(plan), plan) == REASON_OK


def test_a_model_answer_with_the_wrong_keys_gives_the_keys_mismatch_reason():
    plan = plan_of_full_report()
    model = FakeTextModel()
    model.answer = {"summary": "x"}

    result = compose(plan, model)

    assert result.reason == REASON_KEYS_MISMATCH
    assert result.passed is False


def test_a_model_answer_that_passes_gives_the_ok_reason():
    plan = plan_of_full_report()
    model = FakeTextModel()
    model.answer = dict(fallback(plan))

    assert compose(plan, model).reason == REASON_OK


def test_a_model_text_that_fails_the_check_gives_that_check_reason():
    plan = plan_of_full_report()
    model = FakeTextModel()
    model.answer = _changed(plan, lambda texts: texts.update(summary=texts["summary"] + " 3"))

    result = compose(plan, model)

    assert result.reason == REASON_DIGIT
    assert result.passed is False


def test_no_model_gives_the_no_model_reason():
    assert compose(plan_of_full_report(), None).reason == REASON_NO_MODEL


def test_a_model_error_gives_the_reason_the_error_carries():
    plan = plan_of_full_report()
    model = FakeTextModel()
    model.error = ProgressTextError("synthetic failure", REASON_MAX_TOKENS)

    assert compose(plan, model).reason == REASON_MAX_TOKENS


def test_a_failed_bedrock_call_gives_the_call_failed_reason():
    plan = plan_of_full_report()
    model = BedrockTextModel(FakeClient(error=RuntimeError("synthetic")), model_id="m")

    assert compose(plan, model).reason == REASON_CALL_FAILED


def test_a_bedrock_answer_cut_at_the_token_limit_gives_the_max_tokens_reason():
    plan = plan_of_full_report()
    reply = {**tool_reply(fallback(plan)), "stopReason": "max_tokens"}
    model = BedrockTextModel(FakeClient(reply=reply), model_id="m")

    result = compose(plan, model)

    assert result.reason == REASON_MAX_TOKENS
    assert result.passed is False


def test_a_bedrock_answer_without_the_tool_gives_the_bad_shape_reason():
    plan = plan_of_full_report()
    model = BedrockTextModel(
        FakeClient(reply={"output": {"message": {"content": []}}}), model_id="m"
    )

    assert compose(plan, model).reason == REASON_BAD_SHAPE


def test_a_good_bedrock_answer_gives_the_ok_reason():
    plan = plan_of_full_report()
    model = BedrockTextModel(FakeClient(reply=tool_reply(fallback(plan))), model_id="m")

    result = compose(plan, model)

    assert result.reason == REASON_OK
    assert result.passed is True


def test_a_bedrock_answer_with_a_non_text_value_gives_the_bad_shape_reason():
    plan = plan_of_full_report()
    texts = dict(fallback(plan))
    texts["summary"] = 12
    model = BedrockTextModel(FakeClient(reply=tool_reply(texts)), model_id="m")

    assert compose(plan, model).reason == REASON_BAD_SHAPE
