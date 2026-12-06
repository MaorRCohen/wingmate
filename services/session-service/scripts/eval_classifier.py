"""Classifies the eval messages by depth and needs_library, in the session-service container.

Real Bedrock. Read-only: it prints the depth and needs_library of every message, then the totals.
Expected: needs_library true for the 15 eval queries and the 2 light_practical messages, and false
for the 5 negatives (small talk and off-topic). The negatives are expected to be light depth. A
failed classification is deep with needs_library true, as in the app (app.safety.decision.assess).
The messages are synthetic.

    docker compose exec -T session-service python - < scripts/eval_classifier.py

The eval set is data/eval_queries.json. The working directory in the container is /app, where the
image has it.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from app.depth import Depth
from app.safety.classifier import BedrockClassifier, build_classifier_client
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
    except Exception as exc:  # the message is scrubbed; the traceback is not printed
        print(scrub(f"failed: {type(exc).__name__}: {exc}"), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
