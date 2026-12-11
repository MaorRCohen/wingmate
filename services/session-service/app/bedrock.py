"""The Bedrock runtime client every model call goes through: a read timeout, and a set number of
botocore retries. Retries use the adaptive mode, which also slows the calls down when Bedrock
throttles them.

botocore retries on its own by default. Here the count is set per client: 0 for the safety
classifier and the embeddings, so a call that gives up fails at once. The chat model gets one retry.
"""

from __future__ import annotations

import boto3
from botocore.client import BaseClient
from botocore.config import Config


def bedrock_runtime_client(region_name: str, timeout_s: float, *, retries: int = 0) -> BaseClient:
    """Creating the client does not call AWS: credentials come from the EC2 role at call time.

    retries counts the retries after a failed call, as botocore does: 0 means one attempt.
    """
    return boto3.client(
        "bedrock-runtime",
        region_name=region_name,
        config=Config(
            connect_timeout=timeout_s,
            read_timeout=timeout_s,
            retries={"mode": "adaptive", "max_attempts": retries},
        ),
    )
