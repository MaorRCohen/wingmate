"""Embeddings on Amazon Bedrock with Cohere Embed multilingual v3. Shared by knowledge-service and
session-service, which both search Hebrew text.

Cohere needs an input_type: "search_document" for text that is stored, "search_query" for the text
a search is made with. A request carries at most MAX_TEXTS_PER_REQUEST texts. The Bedrock client
is passed in, so tests can stub it and never reach the network.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

DEFAULT_EMBED_MODEL_ID = "cohere.embed-multilingual-v3"
EMBEDDING_DIM = 1024  # Cohere Embed multilingual v3. A different size needs a new migration.
MAX_TEXTS_PER_REQUEST = 96
SEARCH_DOCUMENT = "search_document"
SEARCH_QUERY = "search_query"


class EmbeddingError(ValueError):
    """Bedrock answered with other than one vector of EMBEDDING_DIM per text."""


def embed_texts(
    runtime: Any, model_id: str, texts: Sequence[str], input_type: str
) -> list[list[float]]:
    """One vector per text, in order. Longer lists are sent in batches of MAX_TEXTS_PER_REQUEST."""
    vectors: list[list[float]] = []
    for start in range(0, len(texts), MAX_TEXTS_PER_REQUEST):
        batch = list(texts[start : start + MAX_TEXTS_PER_REQUEST])
        body = {"texts": batch, "input_type": input_type, "truncate": "END"}
        response = runtime.invoke_model(
            modelId=model_id,
            body=json.dumps(body),
            contentType="application/json",
            accept="application/json",
        )
        embeddings = json.loads(response["body"].read())["embeddings"]
        if len(embeddings) != len(batch) or any(len(v) != EMBEDDING_DIM for v in embeddings):
            raise EmbeddingError(
                f"expected {len(batch)} vectors of {EMBEDDING_DIM} dimensions from {model_id}"
            )
        vectors.extend(embeddings)
    return vectors
