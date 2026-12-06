"""The session-service embeddings: the Cohere request body and input_type per use.

Bedrock is stubbed: no network. Synthetic data only.
"""

import io
import json

import pytest
from wingmate_common.embeddings import EMBEDDING_DIM, MAX_TEXTS_PER_REQUEST

from app.agent.cohere_embeddings import CohereEmbeddings
from app.settings import Settings

MODEL_ID = "cohere.embed-multilingual-v3"


class StubBedrockRuntime:
    def __init__(self, dim: int = EMBEDDING_DIM) -> None:
        self.calls: list[dict] = []
        self._dim = dim

    def invoke_model(self, **kwargs):
        self.calls.append(kwargs)
        texts = json.loads(kwargs["body"])["texts"]
        payload = {"embeddings": [[0.25] * self._dim for _ in texts], "response_type": "x"}
        return {"body": io.BytesIO(json.dumps(payload).encode())}


def test_the_default_model_is_cohere_in_code():
    assert Settings().embed_model_id == MODEL_ID


def test_documents_are_stored_as_search_document_with_the_cohere_body():
    runtime = StubBedrockRuntime()

    vectors = CohereEmbeddings(MODEL_ID, runtime).embed_documents(["Noa likes tea"])

    assert vectors == [[0.25] * EMBEDDING_DIM]
    call = runtime.calls[0]
    assert call["modelId"] == MODEL_ID
    assert json.loads(call["body"]) == {
        "texts": ["Noa likes tea"],
        "input_type": "search_document",
        "truncate": "END",
    }


def test_a_query_is_sent_as_search_query():
    runtime = StubBedrockRuntime()

    vector = CohereEmbeddings(MODEL_ID, runtime).embed_query("Noa is new in town")

    assert vector == [0.25] * EMBEDDING_DIM
    assert json.loads(runtime.calls[0]["body"])["input_type"] == "search_query"


def test_long_lists_are_batched_at_96_texts():
    runtime = StubBedrockRuntime()
    texts = [f"memory {number}" for number in range(MAX_TEXTS_PER_REQUEST + 1)]

    CohereEmbeddings(MODEL_ID, runtime).embed_documents(texts)

    sizes = [len(json.loads(call["body"])["texts"]) for call in runtime.calls]
    assert sizes == [MAX_TEXTS_PER_REQUEST, 1]


def test_a_wrong_vector_size_is_refused():
    runtime = StubBedrockRuntime(dim=EMBEDDING_DIM - 1)

    with pytest.raises(ValueError, match="expected"):
        CohereEmbeddings(MODEL_ID, runtime).embed_query("Noa is new in town")
