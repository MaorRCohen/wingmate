"""Scoring for the strength eval cases (evals/strength_cases.json). Pure: no model, no network.

A case passes when every expected strength was found and no forbidden one was. The runner
(scripts/eval_strengths.py) makes the model's answers; this module only judges them.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.session_client import TranscriptMessage

CASES_PATH = Path(__file__).resolve().parent.parent / "evals" / "strength_cases.json"


@dataclass(frozen=True)
class StrengthCase:
    id: str
    messages: list[TranscriptMessage]
    expected: frozenset[str]
    forbidden: frozenset[str]


def load_cases(path: Path = CASES_PATH) -> list[StrengthCase]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return [_case(item) for item in data["cases"]]


def _case(item: dict[str, Any]) -> StrengthCase:
    messages = [
        TranscriptMessage(role=message["role"], text=message["text"])
        for message in item["messages"]
    ]
    return StrengthCase(
        id=item["id"],
        messages=messages,
        expected=frozenset(item["expected"]),
        forbidden=frozenset(item["forbidden"]),
    )


def passed(case: StrengthCase, found: Iterable[str]) -> bool:
    """True when every expected strength was found and no forbidden one was."""
    found_set = set(found)
    return case.expected <= found_set and not (case.forbidden & found_set)
