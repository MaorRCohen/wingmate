"""The words of a progress email: the model writes the sentences, code fills the numbers and names.

Every fact in the email (a count, a share, a feeling, a task, a quote from her) is a slot: a name in
braces, like {talks}. The code fills each slot with its value after the model has answered, so the
model never writes a number or a fact, only the sentences around them.

The plan says which texts the email has (summary, last_talk, strengths, helped, growth_1 to
growth_3) and which slots each one uses. The model answers with one text per key, through a forced
tool call. Its answer is accepted only when it passes check(): exactly the plan's keys, every slot
of the plan used exactly once, no other slot, no digit, no stray brace, and a sensible length. Any
other answer, or a failed call, gives the fixed fallback texts, which use the same slots. Langfuse
records whether the model's text passed and, when it did not, a short reason code (see app.tracing).
The codes are the REASON_ constants below: a word, never text, a value or an address.

Synthetic data only in the tests (persona "Noa"). Nothing here is logged.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from botocore.client import BaseClient

from app.progress_report import NO_FEELINGS_WORD, Report

MAX_TEXT_CHARS = 500
MAX_OUTPUT_TOKENS = 900
TOOL_NAME = "record_progress_texts"
TOKEN = re.compile(r"\{([a-z_0-9]+)\}")
DIGIT = re.compile(r"\d")
MAX_GROWTH_POINTS = 3

# Why the model's text was not used (REASON_OK when it was). Codes only: no text, no values.
REASON_OK = "ok"
REASON_NO_MODEL = "no_model"
REASON_CALL_FAILED = "call_failed"
REASON_MAX_TOKENS = "max_tokens"
REASON_BAD_SHAPE = "bad_shape"
REASON_KEYS_MISMATCH = "keys_mismatch"
REASON_EMPTY_OR_TOO_LONG = "empty_or_too_long"
REASON_DIGIT = "digit"
REASON_BRACE = "brace"
REASON_UNKNOWN_SLOT = "unknown_slot"
REASON_SLOT_COUNT = "slot_count"
STOP_REASON_MAX_TOKENS = "max_tokens"  # the stopReason Bedrock gives when the answer is cut off

SYSTEM_PROMPT = """You write the sentences of a short progress email for one woman, in Hebrew.
The email reports on her last four weeks of supportive conversations with an AI companion. Answer
only with the tool.

Rules:
- Write in Hebrew, warm and plain, addressing her in the feminine second person (את, לך, שלך).
- Each text is a sentence or two. Use every slot you are given exactly once across all the texts,
  written exactly as shown, with its braces, for example {talks}. Do not write any other braces.
- Do not write any digit, and do not write any number. Numbers are filled in by the system.
- Do not invent a feeling, a person, a place or a task. Use only what the slots carry.
- Never mention minutes, the budget, payment, Premium or a deadline.
- Never describe her as weak. Growth points are a next step, something small she can try.
- The companion is a safe space: say it where it fits, in your own words."""

TEXT_KEYS = ("summary", "last_talk", "strengths", "helped")


class ProgressTextError(Exception):
    """The model did not give a usable answer. `reason` is the REASON_ code that says why."""

    def __init__(self, message: str, reason: str = REASON_CALL_FAILED) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class Plan:
    """The texts of the email, each with the slots it uses, and the value of every slot."""

    keys: dict[str, tuple[str, ...]]
    values: dict[str, str]

    def required(self) -> set[str]:
        return {slot for slots in self.keys.values() for slot in slots}


@dataclass(frozen=True)
class ProgressText:
    texts: dict[str, str]  # text key -> text with slots still in braces
    reason: str  # REASON_OK when the model's own text passed the check, else why it did not

    @property
    def passed(self) -> bool:
        return self.reason == REASON_OK


class TextModel(Protocol):
    def write(self, prompt: str, keys: tuple[str, ...]) -> dict[str, Any]: ...


def plan_for(report: Report) -> Plan:
    """The texts this report needs, and the slot values. Sections without data are left out."""
    values: dict[str, str] = {
        "talks": str(report.talks),
        "first_feelings": report.first_feelings,
        "last_feelings": report.last_feelings,
        "talk_feelings": report.last_talk.feelings or NO_FEELINGS_WORD,
    }
    keys: dict[str, tuple[str, ...]] = {"summary": ("talks", "first_feelings", "last_feelings")}
    text_slot, result_slot = _last_talk_task(report, values)
    keys["last_talk"] = tuple(slot for slot in ("talk_feelings", text_slot, result_slot) if slot)
    if report.groups:
        top = max(
            report.groups, key=lambda line: (line.band.last - line.band.first, line.band.last)
        )
        values["strength_group"] = top.label
        keys["strengths"] = ("strength_group",)
    helped = _helped_slots(report, values)
    if helped:
        keys["helped"] = helped
    for index, point in enumerate(report.growth, start=1):
        values.update(point.slots)
        keys[f"growth_{index}"] = tuple(sorted(point.slots))
    return Plan(keys=keys, values=values)


def _last_talk_task(report: Report, values: dict[str, str]) -> tuple[str | None, str | None]:
    """The slot names of the last talk's task: always a pair, (None, None) when it had no task.
    The values of the names returned are set in `values`."""
    last = report.last_talk
    if last.task_text is None or last.task_result is None:
        return None, None
    values["task_text"] = last.task_text
    values["task_result"] = last.task_result
    return "task_text", "task_result"


def _helped_slots(report: Report, values: dict[str, str]) -> tuple[str, ...]:
    slots: list[str] = []
    for index, title in enumerate(report.helped_titles, start=1):
        values[f"card_{index}"] = title
        slots.append(f"card_{index}")
    if report.tip is not None:
        values["tip"] = f"״{report.tip}״"  # her own words, in quotes
        slots.append("tip")
    return tuple(slots)


def fill(text: str, values: Mapping[str, str]) -> str:
    """The text with every slot replaced by its value. A slot with no value stays as it is."""
    return TOKEN.sub(lambda match: values.get(match.group(1), match.group(0)), text)


def check(texts: Mapping[str, Any], plan: Plan) -> bool:
    """True when the texts are exactly the plan's (see check_reason)."""
    return check_reason(texts, plan) == REASON_OK


def check_reason(texts: Mapping[str, Any], plan: Plan) -> str:
    """REASON_OK when the texts are exactly the plan's: every key, each slot once, nothing else.
    Otherwise the code of the first rule the texts break."""
    if set(texts) != set(plan.keys):
        return REASON_KEYS_MISMATCH
    found: list[str] = []
    for text in texts.values():
        if not isinstance(text, str):
            return REASON_BAD_SHAPE
        if not _sound(text):
            return REASON_EMPTY_OR_TOO_LONG
        found += TOKEN.findall(text)
        rest = TOKEN.sub("", text)
        if DIGIT.search(rest):
            return REASON_DIGIT
        if "{" in rest or "}" in rest:
            return REASON_BRACE
    if any(slot not in plan.required() for slot in found):
        return REASON_UNKNOWN_SLOT
    if Counter(found) != Counter(dict.fromkeys(plan.required(), 1)):
        return REASON_SLOT_COUNT
    return REASON_OK


def _sound(text: str) -> bool:
    return 0 < len(text.strip()) <= MAX_TEXT_CHARS


def fallback(plan: Plan) -> dict[str, str]:
    """The fixed texts. They use the same slots, so the email reads the same whichever path ran."""
    texts = {"summary": _SUMMARY_FALLBACK}
    texts["last_talk"] = _last_talk_fallback(plan.keys["last_talk"])
    if "strengths" in plan.keys:
        texts["strengths"] = "ראיתי בך {strength_group} לאורך השיחות האלה, גם כשקשה."
    if "helped" in plan.keys:
        texts["helped"] = _helped_fallback(plan.keys["helped"])
    for key, slots in plan.keys.items():
        if key.startswith("growth_"):
            texts[key] = _growth_fallback(slots)
    return texts


_SUMMARY_FALLBACK = (
    "ב-{talks} השיחות של ארבעת השבועות האלה עלו בהתחלה בעיקר {first_feelings}, "
    "ובשבועיים האחרונים {last_feelings}."
)


def _last_talk_fallback(slots: tuple[str, ...]) -> str:
    if "task_text" in slots:
        return "בשיחה האחרונה עלו {talk_feelings}. המשימה שקבעתן: {task_text}, {task_result}."
    return "בשיחה האחרונה עלו {talk_feelings}."


def _helped_fallback(slots: tuple[str, ...]) -> str:
    cards = [f"{{{slot}}}" for slot in slots if slot.startswith("card_")]
    pieces = []
    if cards:
        pieces.append("עזרו לך במיוחד: " + ", ".join(cards))
    if "tip" in slots:
        pieces.append("ומשהו שלמדת לעצמך: {tip}")
    return ". ".join(pieces) + "."


def _growth_fallback(slots: tuple[str, ...]) -> str:
    if "growth_feeling" in slots:
        when = " בעיקר {when}" if "when" in slots else ""
        return (
            "{growth_feeling} עדיין מופיעה בשיחות" + when + ". "
            "כדאי לחשוב מראש על דבר קטן אחד שיכול להקל."
        )
    if "open_task" in slots:
        return (
            "המשימה {open_task} עוד מחכה. אפשר לפרק אותה לצעד קטן יותר, "
            "רק לבדוק מה אפשר לעשות כבר השבוע."
        )
    return "השינוי הקטן ביותר היה ב{growth_group}. ניסיון קטן אחד בשבוע, דבר חדש, יכול לעזור לגדול."


def compose(plan: Plan, model: TextModel | None) -> ProgressText:
    """The model's texts when they pass the check, otherwise the fallback, with the reason it was
    not used. A failed call is a fallback too, and never an error for the caller."""
    if model is None:
        return ProgressText(texts=fallback(plan), reason=REASON_NO_MODEL)
    try:
        answer = model.write(prompt_for(plan), tuple(plan.keys))
    except ProgressTextError as exc:
        return ProgressText(texts=fallback(plan), reason=exc.reason)
    reason = check_reason(answer, plan)
    if reason == REASON_OK:
        return ProgressText(texts=dict(answer), reason=REASON_OK)
    return ProgressText(texts=fallback(plan), reason=reason)


def prompt_for(plan: Plan) -> str:
    """The texts to write, and the slots each one uses with what it stands for. Values are not
    shown with their numbers: the model writes the slot, the system fills it."""
    lines = ["Write these texts. Each key holds one text; use the slots listed for it."]
    for key, slots in plan.keys.items():
        lines.append(f"- {key}: uses {', '.join('{' + slot + '}' for slot in slots)}")
    lines.append("")
    lines.append("What each slot stands for:")
    lines.extend(
        f"- {{{slot}}}: {SLOT_MEANING.get(slot, 'a value from her talks')}"
        for slot in plan.required()
    )
    return "\n".join(lines)


SLOT_MEANING = {
    "talks": "how many talks she had in these four weeks",
    "first_feelings": "the feelings that came up most in the first two weeks",
    "last_feelings": "the feelings that came up most in the last two weeks",
    "talk_feelings": "the feelings of her latest talk",
    "task_text": "the small real-world task she agreed on in that talk",
    "task_result": "how that task went (done, skipped, or still open)",
    "strength_group": "the strength she showed most, as a short noun phrase",
    "card_1": "a research idea that helped her most",
    "card_2": "a second research idea that helped her",
    "tip": "something she said she learned about herself, in her words",
    "growth_feeling": "a hard feeling that came up again and again",
    "when": "the time of day that feeling came up most (evening)",
    "open_task": "a task that is still open",
    "growth_group": "the strength that changed least, as a short noun phrase",
}


class BedrockTextModel:
    """The progress texts through one forced tool call. No temperature is sent."""

    def __init__(self, client: BaseClient, *, model_id: str) -> None:
        self._client = client
        self._model_id = model_id

    def write(self, prompt: str, keys: tuple[str, ...]) -> dict[str, Any]:
        try:
            reply = self._client.converse(
                modelId=self._model_id,
                system=[{"text": SYSTEM_PROMPT}],
                messages=[{"role": "user", "content": [{"text": prompt}]}],
                toolConfig=_tool_config(keys),
                inferenceConfig={"maxTokens": MAX_OUTPUT_TOKENS},
            )
        except Exception as exc:
            raise ProgressTextError("the progress text call failed", REASON_CALL_FAILED) from exc
        if _cut_off(reply):
            raise ProgressTextError("the answer stopped at the token limit", REASON_MAX_TOKENS)
        return _answer_from(reply)


def _tool_config(keys: tuple[str, ...]) -> dict[str, Any]:
    properties = {key: {"type": "string"} for key in keys}
    return {
        "tools": [
            {
                "toolSpec": {
                    "name": TOOL_NAME,
                    "description": "Records the texts of one progress email.",
                    "inputSchema": {
                        "json": {
                            "type": "object",
                            "properties": properties,
                            "required": list(keys),
                        }
                    },
                }
            }
        ],
        "toolChoice": {"tool": {"name": TOOL_NAME}},
    }


def _cut_off(reply: Any) -> bool:
    """True when Bedrock stopped the answer at the output token limit (its stopReason)."""
    return isinstance(reply, dict) and reply.get("stopReason") == STOP_REASON_MAX_TOKENS


def _answer_from(reply: dict[str, Any]) -> dict[str, Any]:
    try:
        content = reply["output"]["message"]["content"]
        answers = [
            block["toolUse"]["input"]
            for block in content
            if "toolUse" in block and block["toolUse"]["name"] == TOOL_NAME
        ]
    except (KeyError, TypeError) as exc:
        raise ProgressTextError("the answer was not the expected shape", REASON_BAD_SHAPE) from exc
    if len(answers) != 1 or not isinstance(answers[0], dict):
        raise ProgressTextError("the answer did not use the texts tool once", REASON_BAD_SHAPE)
    return answers[0]
