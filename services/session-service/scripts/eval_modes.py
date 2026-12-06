"""Classifies the eval messages by conversation mode, inside the running session-service container.

Real Bedrock. Read-only: it prints each mode and the totals. The 15 eval queries are expected to be
therapist; the 5 negatives (small talk) are expected to be friend. A failed classification is
therapist, as in the app (app.safety.decision.assess). The messages are synthetic.

    docker compose exec -T session-service python - < scripts/eval_modes.py

The eval set is data/eval_queries.json. The working directory in the container is /app, where the
image has it.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from app.modes import Mode
from app.safety.classifier import BedrockClassifier, build_classifier_client
from app.safety.decision import assess
from app.settings import Settings

EVAL_PATH = Path("data") / "eval_queries.json"
SECRET_HINTS = ("PASSWORD", "SECRET", "TOKEN", "KEY", "URL")


def scrub(text: str) -> str:
    """Hides the values of secret-looking environment variables in an error message."""
    for name, value in os.environ.items():
        if value and len(value) >= 6 and any(hint in name.upper() for hint in SECRET_HINTS):
            text = text.replace(value, "***")
    return text


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    settings = Settings()
    data = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    therapist_texts = [item["query"] for item in data["queries"]]
    friend_texts = list(data.get("negatives", []))
    classifier = BedrockClassifier(
        build_classifier_client(settings),
        model_id=settings.chat_model_id,
        context_messages=settings.safety_context_messages,
    )
    try:
        totals: dict[str, int] = {}
        for expected, texts in ((Mode.THERAPIST, therapist_texts), (Mode.FRIEND, friend_texts)):
            print(f"\nexpected {expected.value}: {len(texts)} messages")
            correct = 0
            for text in texts:
                mode = assess(text, [], careful_mode=False, classifier=classifier).mode
                correct += mode is expected
                print(f"    {mode.value:9} {text}")
            totals[expected.value] = correct
            print(f"    -> {correct} of {len(texts)} classified as {expected.value}")
        print(
            f"\ntotals: therapist {totals['therapist']} of {len(therapist_texts)}, "
            f"friend {totals['friend']} of {len(friend_texts)}"
        )
    except Exception as exc:  # the message is scrubbed; the traceback is not printed
        print(scrub(f"failed: {type(exc).__name__}: {exc}"), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
