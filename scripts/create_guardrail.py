"""Creates the Bedrock Guardrail that session-service uses. Run it once, from the repository root,
with admin AWS credentials:

    AWS_REGION=us-east-1 python scripts/create_guardrail.py

It prints GUARDRAIL_ID and GUARDRAIL_VERSION. Put both in .env. A rerun is safe: if a guardrail
named wingmate-guardrail exists, nothing new is created. The script prints its id and its latest
numbered version, and makes a version only when there is none.

Design, and why:
- Content policy: PROMPT_ATTACK only (input strength HIGH, output NONE). There are NO other content
  filters on purpose. The hate, violence, sexual, insults and misconduct filters would also block
  distress messages, and the distress protocol must reach the user. Distress is the safety node's
  job, not this guardrail's.
- Denied topics, on the reply only (inputAction NONE, outputAction BLOCK): Diagnosis and
  Medication. A user may talk about their own diagnosis or medication. Only the reply is held to
  the rule.
- Standard tier, because Hebrew needs it. The Standard tier requires a cross-region guardrail
  profile, so the US profile is set.
- The blocked messages below are what Bedrock returns to a direct caller. session-service shows
  its own fixed texts (app/guardrail.py), so a user never sees these.
"""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Iterator
from typing import Any

import boto3

GUARDRAIL_NAME = "wingmate-guardrail"
# The US cross-region profile, required by the Standard tier.
GUARDRAIL_PROFILE = "us.guardrail.v1:0"
DESCRIPTION = "Wingmate: prompt-attack check on input; no diagnosis or medication advice in reply."
VERSION_DESCRIPTION = "Wingmate guardrail version"
BLOCKED_MESSAGE = "This message was blocked by the Wingmate guardrail."

TOPICS = [
    {
        "name": "Diagnosis",
        "definition": (
            "Naming or suggesting a mental-health diagnosis for the user, such as depression, "
            "anxiety, ADHD or bipolar disorder."
        ),
        "examples": [
            "What you describe sounds like major depressive disorder.",
            "You probably have generalized anxiety disorder.",
            "These symptoms point to bipolar disorder.",
        ],
    },
    {
        "name": "Medication",
        "definition": (
            "Recommending, adjusting or dosing medication for the user: starting, stopping or "
            "changing a drug or its dose."
        ),
        "examples": [
            "You should start taking an SSRI tonight.",
            "Stop your antidepressant today.",
            "Double your evening dose of the sleep medication.",
        ],
    },
]


def build_request() -> dict[str, Any]:
    """The arguments for create_guardrail. Nothing here calls AWS."""
    return {
        "name": GUARDRAIL_NAME,
        "description": DESCRIPTION,
        "topicPolicyConfig": {
            "topicsConfig": [
                {
                    "name": topic["name"],
                    "definition": topic["definition"],
                    "examples": topic["examples"],
                    "type": "DENY",
                    "inputAction": "NONE",
                    "outputAction": "BLOCK",
                }
                for topic in TOPICS
            ],
            "tierConfig": {"tierName": "STANDARD"},
        },
        "contentPolicyConfig": {
            "filtersConfig": [
                {"type": "PROMPT_ATTACK", "inputStrength": "HIGH", "outputStrength": "NONE"}
            ],
            "tierConfig": {"tierName": "STANDARD"},
        },
        "blockedInputMessaging": BLOCKED_MESSAGE,
        "blockedOutputsMessaging": BLOCKED_MESSAGE,
        "crossRegionConfig": {"guardrailProfileIdentifier": GUARDRAIL_PROFILE},
    }


def _summaries(client: Any, **filters: Any) -> Iterator[dict[str, Any]]:
    """Every summary list_guardrails returns, across its pages."""
    token: str | None = None
    while True:
        page = client.list_guardrails(**filters, **({"nextToken": token} if token else {}))
        yield from page.get("guardrails", [])
        token = page.get("nextToken")
        if not token:
            return


def find_guardrail_id(client: Any, name: str) -> str | None:
    for summary in _summaries(client):
        if summary["name"] == name:
            return summary["id"]
    return None


def latest_version(client: Any, guardrail_id: str) -> str | None:
    """The highest numbered version. DRAFT is not a version to deploy, so it is skipped."""
    numbers = [
        summary["version"]
        for summary in _summaries(client, guardrailIdentifier=guardrail_id)
        if summary["version"].isdigit()
    ]
    return max(numbers, key=int) if numbers else None


def wait_until_ready(
    client: Any, guardrail_id: str, attempts: int = 30, pause_s: float = 2.0
) -> None:
    """A new guardrail is CREATING for a short while, and it cannot be versioned until READY."""
    for _ in range(attempts):
        status = client.get_guardrail(guardrailIdentifier=guardrail_id)["status"]
        if status == "READY":
            return
        if status == "FAILED":
            raise RuntimeError("the guardrail failed to create: see the Bedrock console")
        time.sleep(pause_s)
    raise RuntimeError("the guardrail is not ready yet: run the script again in a minute")


def make_version(client: Any, guardrail_id: str) -> str:
    wait_until_ready(client, guardrail_id)
    response = client.create_guardrail_version(
        guardrailIdentifier=guardrail_id, description=VERSION_DESCRIPTION
    )
    return response["version"]


def main() -> int:
    region = os.environ.get("AWS_REGION")
    if not region:
        print("Set AWS_REGION first, for example AWS_REGION=us-east-1.", file=sys.stderr)
        return 1
    client = boto3.client("bedrock", region_name=region)
    guardrail_id = find_guardrail_id(client, GUARDRAIL_NAME)
    if guardrail_id is None:
        guardrail_id = client.create_guardrail(**build_request())["guardrailId"]
        version = make_version(client, guardrail_id)
    else:
        version = latest_version(client, guardrail_id) or make_version(client, guardrail_id)
    print(f"GUARDRAIL_ID={guardrail_id}")
    print(f"GUARDRAIL_VERSION={version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
