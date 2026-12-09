"""The summary model: one Bedrock call per part, answered through a forced tool call.

The answer has a fixed shape (the tool's input schema), so no free text is parsed. No temperature
is sent: the model's default is used. Any failure is a SummaryModelError, and the caller saves
nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from botocore.client import BaseClient
from pydantic import BaseModel, Field, ValidationError
from wingmate_common.feelings import FEELINGS
from wingmate_common.strengths import STRENGTHS

MODEL_ID = "us.anthropic.claude-haiku-5-5"
TOOL_NAME = "record_part_summary"
MAX_OUTPUT_TOKENS = 1024
MAX_TIPS_IN_ANSWER = 5
MAX_STRENGTHS_IN_ANSWER = 2

FEELING_IDS = [item.id for item in FEELINGS]
FEELING_LIST = "\n".join(f"- {item.id} ({item.label})" for item in FEELINGS)
STRENGTH_IDS = [item.id for item in STRENGTHS]
STRENGTH_LIST = "\n".join(f"- {item.id} ({item.name}): {item.definition}" for item in STRENGTHS)

SYSTEM_PROMPT = f"""You write a short internal record of one part of a supportive conversation.
The conversation is in Hebrew. Answer only with the tool.

Rules:
- topics: what the part was about, in Hebrew, at most two sentences. No names of people or places.
- feelings: ids from this list only, several are allowed. Use [] when none fits.
{FEELING_LIST}
- helped_cards: the ids of the research cards (listed with the conversation) that the person said
  helped them. Only ids from that list. Use [] when none did.
- user_tips: things the person herself said she did and that helped her, rewritten in general words,
  in Hebrew, at most {MAX_TIPS_IN_ANSWER}. No names, places or personal details. Use [] when there
  are none. Each tip has message_index: the number in brackets of the USER message where she said
  she did it. A suggestion the agent made is not a tip, so never give the number of an agent line.
- strengths: at most {MAX_STRENGTHS_IN_ANSWER} character strengths that she SHOWED in this part (in
  what she did, chose or said about herself), from this list only. Use [] when none is clear. Never
  guess a strength from a feeling alone. Each one has how: one short Hebrew sentence on how she
  showed it, in general words. how is for the team only and is never shown to her.
{STRENGTH_LIST}
The conversation lines start with a number in brackets and the speaker: [n] user, or [n] agent.
Do not add anything the conversation does not say."""


class SummaryModelError(Exception):
    """The summary could not be made: the call failed, or the answer was not the expected shape."""


class TipDraft(BaseModel):
    """One tip as the model gives it: its text, and the number of the user message it came from.

    The index may be missing: the code then drops the tip (see app.summary.checked_summary).
    """

    text: str = ""
    message_index: int | None = None


class StrengthDraft(BaseModel):
    """One strength as the model gives it: its id and the internal note on how it was shown."""

    id: str = ""
    how: str = ""


class SummaryDraft(BaseModel):
    """The model's answer, before the code checks it (see app.summary.checked_summary)."""

    topics: str = ""
    feelings: list[str] = Field(default_factory=list)
    helped_cards: list[int] = Field(default_factory=list)
    user_tips: list[TipDraft] = Field(default_factory=list)
    strengths: list[StrengthDraft] = Field(default_factory=list)


@dataclass(frozen=True)
class ModelUsage:
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class ModelReply:
    draft: SummaryDraft
    usage: ModelUsage


class SummaryModel(Protocol):
    def summarize(self, prompt: str) -> ModelReply: ...


TOOL_CONFIG: dict[str, Any] = {
    "tools": [
        {
            "toolSpec": {
                "name": TOOL_NAME,
                "description": "Records the summary of one part of the conversation.",
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "topics": {"type": "string"},
                            "feelings": {"type": "array", "items": {"enum": FEELING_IDS}},
                            "helped_cards": {"type": "array", "items": {"type": "integer"}},
                            "strengths": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "id": {"type": "string", "enum": STRENGTH_IDS},
                                        "how": {"type": "string"},
                                    },
                                    "required": ["id", "how"],
                                },
                                "maxItems": MAX_STRENGTHS_IN_ANSWER,
                            },
                            "user_tips": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "text": {"type": "string"},
                                        "message_index": {
                                            "type": "integer",
                                            "description": (
                                                "The number in brackets of the user message "
                                                "where she said she did it."
                                            ),
                                        },
                                    },
                                    "required": ["text", "message_index"],
                                },
                                "maxItems": MAX_TIPS_IN_ANSWER,
                            },
                        },
                        "required": [
                            "topics",
                            "feelings",
                            "helped_cards",
                            "user_tips",
                            "strengths",
                        ],
                    }
                },
            }
        }
    ],
    "toolChoice": {"tool": {"name": TOOL_NAME}},
}


class BedrockSummaryModel:
    def __init__(self, client: BaseClient, *, model_id: str) -> None:
        self._client = client
        self._model_id = model_id

    def summarize(self, prompt: str) -> ModelReply:
        try:
            reply = self._client.converse(
                modelId=self._model_id,
                system=[{"text": SYSTEM_PROMPT}],
                messages=[{"role": "user", "content": [{"text": prompt}]}],
                toolConfig=TOOL_CONFIG,
                inferenceConfig={"maxTokens": MAX_OUTPUT_TOKENS},
            )
        except Exception as exc:
            raise SummaryModelError("the summary call failed") from exc
        return _reply_from(reply)


def _reply_from(reply: dict[str, Any]) -> ModelReply:
    try:
        content = reply["output"]["message"]["content"]
        answers = [
            block["toolUse"]["input"]
            for block in content
            if "toolUse" in block and block["toolUse"]["name"] == TOOL_NAME
        ]
        if len(answers) != 1:
            raise SummaryModelError("the answer did not use the summary tool once")
        draft = SummaryDraft.model_validate(answers[0])
        usage = ModelUsage(
            input_tokens=int(reply["usage"]["inputTokens"]),
            output_tokens=int(reply["usage"]["outputTokens"]),
        )
    except (KeyError, TypeError, ValueError, ValidationError) as exc:
        raise SummaryModelError("the answer was not the expected shape") from exc
    return ModelReply(draft=draft, usage=usage)
