"""Cohere Embed on Bedrock, as a LangChain embeddings object for the memory store.

The request is built by wingmate_common.embeddings, the same code knowledge-service uses. This
class only picks the input type: documents (what the store keeps) and queries (what it searches).
"""

from __future__ import annotations

from typing import Any

from langchain_core.embeddings import Embeddings
from wingmate_common.embeddings import SEARCH_DOCUMENT, SEARCH_QUERY, embed_texts


class CohereEmbeddings(Embeddings):
    def __init__(self, model_id: str, client: Any) -> None:
        self.model_id = model_id
        # The Bedrock runtime client, with the configured timeout (see app/bedrock.py).
        self.client = client

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return embed_texts(self.client, self.model_id, texts, SEARCH_DOCUMENT)

    def embed_query(self, text: str) -> list[float]:
        return embed_texts(self.client, self.model_id, [text], SEARCH_QUERY)[0]
