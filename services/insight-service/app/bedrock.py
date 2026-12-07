"""The Bedrock runtime client for summaries: a read timeout, and no retries.

botocore retries on its own by default. Here the count is 0: a summary that fails is retried by the
heartbeat, not by the call. Creating the client does not call AWS: credentials come from the EC2
role at call time.
"""

from __future__ import annotations

import boto3
from botocore.client import BaseClient
from botocore.config import Config


def bedrock_runtime_client(region_name: str, timeout_s: float) -> BaseClient:
    return boto3.client(
        "bedrock-runtime",
        region_name=region_name,
        config=Config(
            connect_timeout=timeout_s,
            read_timeout=timeout_s,
            retries={"max_attempts": 0},  # botocore counts retries, so 0 means one attempt
        ),
    )
