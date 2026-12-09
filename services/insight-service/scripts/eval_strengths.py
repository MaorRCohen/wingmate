"""Runs the strength eval cases through the summary model and prints how each one did.

Not run by the tests and not in CI: it calls Amazon Bedrock with the EC2 role or your AWS
credentials, so a person runs it when the summary prompt or the model changes:

    AWS_REGION=us-east-1 python scripts/eval_strengths.py [path/to/cases.json]

It prints the case id, the strengths the model found, and PASS or FAIL. Nothing else is printed:
the notes on how a strength was shown never leave the model's answer.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.bedrock import bedrock_runtime_client  # noqa: E402
from app.model import BedrockSummaryModel  # noqa: E402
from app.settings import Settings  # noqa: E402
from app.strength_eval import load_cases, passed  # noqa: E402
from app.summary import build_prompt, checked_summary  # noqa: E402


def main(argv: list[str]) -> int:
    settings = Settings()
    model = BedrockSummaryModel(
        bedrock_runtime_client(settings.aws_region, settings.summary_timeout_s),
        model_id=settings.summary_model_id,
    )
    cases = load_cases(Path(argv[0])) if argv else load_cases()
    failures = 0
    for case in cases:
        reply = model.summarize(build_prompt(case.messages))
        found = [item["id"] for item in checked_summary(reply.draft, case.messages).strengths]
        ok = passed(case, found)
        failures += 0 if ok else 1
        print(f"{case.id}: found {sorted(found)} -> {'PASS' if ok else 'FAIL'}")
    print(f"{len(cases) - failures} of {len(cases)} passed")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
