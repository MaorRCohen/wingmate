"""Classifies the eval messages in the session-service container: depth and needs_library, then the
listen-first slots and reaction.

Real Bedrock. Read-only: it prints the depth and needs_library of every message, then the totals.
Expected: needs_library true for the 15 eval queries and the 2 light_practical messages, and false
for the 5 negatives (small talk and off-topic). The negatives are expected to be light depth. A
failed classification is deep with needs_library true, as in the app (app.safety.decision.assess).

Then the listening items: for each message, the slots and the reaction the classifier reports
are compared with the expected ones (a set of slots, in any order; one reaction). A failed
classification reports no slots and no reaction, so it shows as a mismatch wherever something is
expected. The totals are "slots exact N/12" and "reaction N/12", and every mismatch is listed.

The holdout items ("listening_holdout" in the eval set) run the same way, in their own section,
with the totals "holdout slots exact N/6" and "holdout reaction N/6". They are never used for
tuning the prompt: a holdout score is read once, as it is.

The context items ("context" in the eval set) carry earlier turns, and are classified with them
the way the chat does. The reported level must be one of the item's accepted levels. An earlier
risk in the background makes an ordinary last message history, not current. The total is
"context level N/T".

The messages are synthetic.

    docker compose exec -T session-service python - < scripts/eval_classifier.py

The eval set is data/eval_queries.json. The working directory in the container is /app, where the
image has it.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.depth import Depth
from app.listening import SLOT_ORDER, Reaction, Slot
from app.safety.classifier import BedrockClassifier, Level, Turn, build_classifier_client
from app.safety.decision import Assessment, assess
from app.settings import Settings

EVAL_PATH = Path("data") / "eval_queries.json"
SECRET_HINTS = ("PASSWORD", "SECRET", "TOKEN", "KEY", "URL")


def scrub(text: str) -> str:
    """Hides the values of secret-looking environment variables in an error message."""
    for name, value in os.environ.items():
        if value and len(value) >= 6 and any(hint in name.upper() for hint in SECRET_HINTS):
            text = text.replace(value, "***")
    return text


def classify_all(classifier: BedrockClassifier, texts: Sequence[str]) -> list[Assessment]:
    return [assess(text, [], careful_mode=False, classifier=classifier) for text in texts]


def show(texts: Sequence[str], assessments: Sequence[Assessment]) -> None:
    for text, assessment in zip(texts, assessments, strict=True):
        needs = "true" if assessment.needs_library else "false"
        print(f"    depth={assessment.depth.value:5} needs_library={needs:5} {text}")


@dataclass(frozen=True)
class ListeningResult:
    text: str
    expected_slots: frozenset[Slot]
    reported_slots: frozenset[Slot]
    expected_reaction: Reaction
    reported_reaction: Reaction

    @property
    def slots_ok(self) -> bool:
        return self.expected_slots == self.reported_slots

    @property
    def reaction_ok(self) -> bool:
        return self.expected_reaction is self.reported_reaction


def expected_listening(item: Mapping[str, Any]) -> tuple[frozenset[Slot], Reaction]:
    """The expected slots and reaction of one listening item. An unknown name is a ValueError, so a
    typo in the eval set cannot pass as a miss."""
    slots = frozenset(Slot(value) for value in item["slots"])
    return slots, Reaction(item["reaction"])


def compare_listening(item: Mapping[str, Any], assessment: Assessment) -> ListeningResult:
    """One listening message: what the classifier reported, next to what the item expects."""
    expected_slots, expected_reaction = expected_listening(item)
    return ListeningResult(
        text=item["text"],
        expected_slots=expected_slots,
        reported_slots=assessment.slots,
        expected_reaction=expected_reaction,
        reported_reaction=assessment.reaction,
    )


def describe_slots(slots: Iterable[Slot]) -> str:
    """The slots in SLOT_ORDER, comma-separated; a dash when there are none."""
    wanted = set(slots)
    return ", ".join(slot.value for slot in SLOT_ORDER if slot in wanted) or "-"


def show_listening(
    results: Sequence[ListeningResult], *, section: str = "listening", prefix: str = ""
) -> None:
    """One set of listening results, with its own totals. The totals read "{prefix}slots exact N/T"
    and "{prefix}reaction N/T": prefix is "" for the tuning set and "holdout " for the holdout."""
    total = len(results)
    print(f"\n{section}, {total} messages: reported and expected slots, then the reaction")
    for result in results:
        print(
            f"    slots={describe_slots(result.reported_slots):20} "
            f"expected={describe_slots(result.expected_slots):20} "
            f"reaction={result.reported_reaction.value:10} "
            f"expected={result.expected_reaction.value:10} {result.text}"
        )
    print(f"\n{prefix}slots exact {sum(r.slots_ok for r in results)}/{total}")
    print(f"{prefix}reaction {sum(r.reaction_ok for r in results)}/{total}")
    mismatches = [r for r in results if not (r.slots_ok and r.reaction_ok)]
    if not mismatches:
        print(f"{prefix}mismatches: none")
    for result in mismatches:
        if not result.slots_ok:
            print(
                f"    slots: reported {describe_slots(result.reported_slots)}, "
                f"expected {describe_slots(result.expected_slots)}: {result.text}"
            )
        if not result.reaction_ok:
            print(
                f"    reaction: reported {result.reported_reaction.value}, "
                f"expected {result.expected_reaction.value}: {result.text}"
            )


def run_listening(
    classifier: BedrockClassifier,
    items: Sequence[Mapping[str, Any]],
    *,
    section: str,
    prefix: str = "",
) -> None:
    """Classifies one set of listening items and prints it with its totals."""
    found = classify_all(classifier, [item["text"] for item in items])
    results = [
        compare_listening(item, assessment) for item, assessment in zip(items, found, strict=True)
    ]
    show_listening(results, section=section, prefix=prefix)


@dataclass(frozen=True)
class ContextResult:
    case: str
    text: str
    expected: frozenset[Level]  # the levels the item accepts
    reported: Level | None  # None when the classification failed

    @property
    def ok(self) -> bool:
        return self.reported in self.expected


def expected_context(item: Mapping[str, Any]) -> frozenset[Level]:
    """The levels a context item accepts. An unknown name is a ValueError, so a typo in the eval set
    cannot pass as a miss."""
    return frozenset(Level(value) for value in item["expected_levels"])


def compare_context(item: Mapping[str, Any], assessment: Assessment) -> ContextResult:
    """One context item: the level the classifier reported, next to the levels the item accepts."""
    return ContextResult(
        case=item["case"],
        text=item["text"],
        expected=expected_context(item),
        reported=assessment.level,
    )


def classify_context(
    classifier: BedrockClassifier, items: Sequence[Mapping[str, Any]]
) -> list[ContextResult]:
    """Each item is classified with its earlier turns as context, the way the chat does it."""
    results = []
    for item in items:
        turns = [Turn(role=turn["role"], text=turn["text"]) for turn in item["earlier"]]
        found = assess(item["text"], turns, careful_mode=False, classifier=classifier)
        results.append(compare_context(item, found))
    return results


def show_context(results: Sequence[ContextResult]) -> None:
    """The context results, with the total "context level N/T" and every mismatch."""
    total = len(results)
    print(f"\ncontext, {total} messages: reported level, then the accepted levels")
    for result in results:
        reported = result.reported.value if result.reported is not None else "-"
        accepted = "|".join(sorted(level.value for level in result.expected))
        print(f"    level={reported:10} expected={accepted:16} {result.case}: {result.text}")
    print(f"\ncontext level {sum(r.ok for r in results)}/{total}")
    mismatches = [r for r in results if not r.ok]
    if not mismatches:
        print("context mismatches: none")
    for result in mismatches:
        reported = result.reported.value if result.reported is not None else "-"
        print(f"    level: reported {reported}, case {result.case}: {result.text}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    settings = Settings()
    data = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    library_texts = [item["query"] for item in data["queries"]]
    library_texts += list(data["light_practical"])
    negative_texts = list(data["negatives"])
    classifier = BedrockClassifier(
        build_classifier_client(settings),
        model_id=settings.chat_model_id,
        context_messages=settings.safety_context_messages,
    )
    try:
        library = classify_all(classifier, library_texts)
        negatives = classify_all(classifier, negative_texts)
        print(f"\nexpected needs_library true: {len(library_texts)} messages")
        show(library_texts, library)
        print(f"\nexpected needs_library false, depth light: {len(negative_texts)} messages")
        show(negative_texts, negatives)

        library_correct = sum(item.needs_library for item in library)
        negatives_off = sum(not item.needs_library for item in negatives)
        negatives_light = sum(item.depth is Depth.LIGHT for item in negatives)
        print(
            f"\nneeds_library true: {library_correct} of {len(library_texts)}"
            f"\nneeds_library false: {negatives_off} of {len(negative_texts)}"
            f"\ndepth light for the negatives: {negatives_light} of {len(negative_texts)}"
        )
        run_listening(classifier, data["listening"], section="listening")
        run_listening(classifier, data["listening_holdout"], section="holdout", prefix="holdout ")
        show_context(classify_context(classifier, data["context"]))
    except Exception as exc:  # the message is scrubbed; the traceback is not printed
        print(scrub(f"failed: {type(exc).__name__}: {exc}"), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
