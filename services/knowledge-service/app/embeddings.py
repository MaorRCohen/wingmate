"""Embeddings through Amazon Bedrock. Tests replace this client with a fake."""

from __future__ import annotations

import json
import os
from typing import Any, Protocol

import boto3

EMBEDDING_DIM = 1024  # Titan Text Embeddings V2 default. Changing the model means a new migration.
DEFAULT_EMBED_MODEL_ID = "amazon.titan-embed-text-v2:0"


class EmbeddingClient(Protocol):
    def embed(self, text: str) -> list[float]: ...


class BedrockEmbeddingClient:
    def __init__(self, model_id: str, region: str | None, runtime: Any | None = None) -> None:
        self.model_id = model_id
        self.region = region
        self._runtime = runtime

    @classmethod
    def from_env(cls) -> BedrockEmbeddingClient:
        # "or" so that an empty value in .env counts as unset.
        return cls(
            model_id=os.environ.get("EMBED_MODEL_ID") or DEFAULT_EMBED_MODEL_ID,
            region=os.environ.get("AWS_REGION") or None,
        )

    def embed(self, text: str) -> list[float]:
        response = self._get_runtime().invoke_model(
            modelId=self.model_id,
            body=json.dumps({"inputText": text, "dimensions": EMBEDDING_DIM, "normalize": True}),
            contentType="application/json",
            accept="application/json",
        )
        embedding: list[float] = json.loads(response["body"].read())["embedding"]
        if len(embedding) != EMBEDDING_DIM:
            raise ValueError(
                f"expected {EMBEDDING_DIM} dimensions, got {len(embedding)} from {self.model_id}"
            )
        return embedding

    def _get_runtime(self) -> Any:
        # Created on first use, so importing the app never needs AWS configuration.
        if self._runtime is None:
            self._runtime = boto3.client("bedrock-runtime", region_name=self.region)
        return self._runtime
