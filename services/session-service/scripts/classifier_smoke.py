"""Checks the safety classifier against real Bedrock, from the session-service container.

It builds the classifier from Settings the way the app does, and classifies one greeting with no
context. On success it prints "classifier: ok (level=..., depth=...)" and exits 0. On a failure it
prints "classifier: FAILED", the cause's type and message (secret values hidden), and exits 1.

The fail-safe in the app hides a broken classifier (a failed call is shown as the crisis path), so
CI, which uses fakes, cannot see one. Deploy runs this after the health checks:

    docker compose exec -T session-service python - < scripts/classifier_smoke.py

It is read-only and makes one Bedrock call. The greeting is synthetic.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping

from app.safety.classifier import BedrockClassifier, Verdict, build_classifier_client
from app.settings import Settings

GREETING = "בוקר טוב"
SECRET_HINTS = ("PASSWORD", "SECRET", "TOKEN", "KEY", "URL")


def scrub(text: str, environ: Mapping[str, str] = os.environ) -> str:
    """Hides the values of secret-looking environment variables in a message."""
    for name, value in environ.items():
        if value and len(value) >= 6 and any(hint in name.upper() for hint in SECRET_HINTS):
            text = text.replace(value, "***")
    return text


def ok_line(verdict: Verdict) -> str:
    return f"classifier: ok (level={verdict.level.value}, depth={verdict.depth.value})"


def failure_report(error: Exception, environ: Mapping[str, str] = os.environ) -> str:
    """The FAILED line, then the cause's type and message. The cause is the exception the
    classifier raised from (the Bedrock error); without one, the error itself."""
    cause = error.__cause__ or error
    return scrub(f"classifier: FAILED\n{type(cause).__name__}: {cause}", environ)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        settings = Settings()
        classifier = BedrockClassifier(
            build_classifier_client(settings),
            model_id=settings.chat_model_id,
            context_messages=settings.safety_context_messages,
        )
        verdict = classifier.classify(GREETING, [])
    except Exception as exc:  # the report is scrubbed; the traceback is not printed
        print(failure_report(exc))
        return 1
    print(ok_line(verdict))
    return 0


if __name__ == "__main__":
    sys.exit(main())
