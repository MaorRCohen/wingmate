import io
import json

import pytest
from wingmate_common.embeddings import MAX_TEXTS_PER_REQUEST

from app.embeddings import EMBEDDING_DIM, BedrockEmbeddingClient

MODEL_ID = "cohere.embed-multilingual-v3"


class StubBedrockRuntime:
    """Stands in for the boto3 bedrock-runtime client. Records calls, never touches the network.

    It answers with one vector per text in the request, as Cohere does.
    """

    def __init__(self, dim: int = EMBEDDING_DIM) -> None:
        self.calls: list[dict] = []
        self._dim = dim

    def invoke_model(self, **kwargs):
        self.calls.append(kwargs)
        texts = json.loads(kwargs["body"])["texts"]
        payload = {"embeddings": [[0.5] * self._dim for _ in texts], "response_type": "x"}
        return {"body": io.BytesIO(json.dumps(payload).encode())}


def client_with(runtime: StubBedrockRuntime) -> BedrockEmbeddingClient:
    return BedrockEmbeddingClient(model_id=MODEL_ID, region="us-east-1", runtime=runtime)


def test_documents_are_sent_as_search_document_with_the_cohere_body():
    runtime = StubBedrockRuntime()

    vectors = client_with(runtime).embed_documents(["מאז שעברתי, אני לבד", "שיחה קצרה"])

    assert vectors == [[0.5] * EMBEDDING_DIM, [0.5] * EMBEDDING_DIM]
    call = runtime.calls[0]
    assert call["modelId"] == MODEL_ID
    assert call["contentType"] == "application/json"
    assert json.loads(call["body"]) == {
        "texts": ["מאז שעברתי, אני לבד", "שיחה קצרה"],
        "input_type": "search_document",
        "truncate": "END",
    }


def test_a_query_is_sent_as_search_query_and_returns_one_vector():
    runtime = StubBedrockRuntime()

    vector = client_with(runtime).embed_query("קשה לי לסמוך על אנשים")

    assert vector == [0.5] * EMBEDDING_DIM
    body = json.loads(runtime.calls[0]["body"])
    assert body["input_type"] == "search_query"
    assert body["texts"] == ["קשה לי לסמוך על אנשים"]


def test_more_than_96_texts_are_sent_in_batches_in_order():
    runtime = StubBedrockRuntime()
    texts = [f"text {number}" for number in range(MAX_TEXTS_PER_REQUEST + 4)]

    vectors = client_with(runtime).embed_documents(texts)

    assert len(vectors) == len(texts)
    batches = [json.loads(call["body"])["texts"] for call in runtime.calls]
    assert [len(batch) for batch in batches] == [MAX_TEXTS_PER_REQUEST, 4]
    assert batches[0] + batches[1] == texts


def test_no_texts_means_no_call():
    runtime = StubBedrockRuntime()

    assert client_with(runtime).embed_documents([]) == []
    assert runtime.calls == []


def test_a_vector_of_the_wrong_size_is_refused():
    runtime = StubBedrockRuntime(dim=EMBEDDING_DIM - 1)

    with pytest.raises(ValueError, match="expected"):
        client_with(runtime).embed_query("קשה לי לסמוך על אנשים")


def test_from_env_reads_model_and_region(monkeypatch):
    monkeypatch.setenv("EMBED_MODEL_ID", "custom.model-id")
    monkeypatch.setenv("AWS_REGION", "eu-west-1")

    client = BedrockEmbeddingClient.from_env()

    assert client.model_id == "custom.model-id"
    assert client.region == "eu-west-1"


def test_from_env_defaults_the_model_id_in_code_when_unset(monkeypatch):
    monkeypatch.delenv("EMBED_MODEL_ID", raising=False)

    assert BedrockEmbeddingClient.from_env().model_id == MODEL_ID


def test_from_env_treats_empty_values_as_unset(monkeypatch):
    monkeypatch.setenv("EMBED_MODEL_ID", "")
    monkeypatch.setenv("AWS_REGION", "")

    client = BedrockEmbeddingClient.from_env()

    assert client.model_id == MODEL_ID
    assert client.region is None
