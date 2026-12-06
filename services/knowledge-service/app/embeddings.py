"""Embeddings through Amazon Bedrock: Cohere Embed multilingual v3 (see wingmate_common.embeddings).

Tests replace this client with a fake. Documents (the research cards and their phrasings) and
queries use different input types, so the two are separate methods.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from typing import Any, Protocol

import boto3
from wingmate_common.embeddings import (
    DEFAULT_EMBED_MODEL_ID,
    EMBEDDING_DIM,
    SEARCH_DOCUMENT,
    SEARCH_QUERY,
    embed_texts,
)

__all__ = ["DEFAULT_EMBED_MODEL_ID", "EMBEDDING_DIM", "BedrockEmbeddingClient", "EmbeddingClient"]


class EmbeddingClient(Protocol):
    # Stored next to every vector, so a vector made by another model is recognised and redone.
    model_id: str

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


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

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return embed_texts(self._get_runtime(), self.model_id, texts, SEARCH_DOCUMENT)

    def embed_query(self, text: str) -> list[float]:
        return embed_texts(self._get_runtime(), self.model_id, [text], SEARCH_QUERY)[0]

    def _get_runtime(self) -> Any:
        # Created on first use, so importing the app never needs AWS configuration.
        if self._runtime is None:
            self._runtime = boto3.client("bedrock-runtime", region_name=self.region)
        return self._runtime
