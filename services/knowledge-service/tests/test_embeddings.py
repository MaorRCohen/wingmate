import io
import json

import pytest

from app.embeddings import EMBEDDING_DIM, BedrockEmbeddingClient

MODEL_ID = "amazon.titan-embed-text-v2:0"


class StubBedrockRuntime:
    """Stands in for the boto3 bedrock-runtime client. Records calls, never touches the network."""

    def __init__(self, embedding: list[float]) -> None:
        self.calls: list[dict] = []
        self._embedding = embedding

    def invoke_model(self, **kwargs):
        self.calls.append(kwargs)
        payload = {"embedding": self._embedding, "inputTextTokenCount": 4}
        return {"body": io.BytesIO(json.dumps(payload).encode())}


def test_embed_calls_the_configured_model_and_returns_the_vector():
    runtime = StubBedrockRuntime([0.5] * EMBEDDING_DIM)
    client = BedrockEmbeddingClient(model_id=MODEL_ID, region="us-east-1", runtime=runtime)

    vector = client.embed("I moved to a new city")

    assert vector == [0.5] * EMBEDDING_DIM
    call = runtime.calls[0]
    assert call["modelId"] == MODEL_ID
    assert json.loads(call["body"]) == {
        "inputText": "I moved to a new city",
        "dimensions": EMBEDDING_DIM,
        "normalize": True,
    }


def test_embed_rejects_a_vector_of_the_wrong_size():
    runtime = StubBedrockRuntime([0.5] * (EMBEDDING_DIM - 1))
    client = BedrockEmbeddingClient(model_id=MODEL_ID, region="us-east-1", runtime=runtime)

    with pytest.raises(ValueError, match="expected"):
        client.embed("I moved to a new city")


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
