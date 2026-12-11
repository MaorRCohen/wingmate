"""The chat model and the embedding model: Bedrock models, via langchain-aws."""

from __future__ import annotations

from langchain_aws import ChatBedrockConverse
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

from app.agent.cohere_embeddings import CohereEmbeddings
from app.bedrock import bedrock_runtime_client
from app.settings import Settings


# The chat model's botocore retries: one more try of a failed call. The reply deadline
# (CHAT_DEADLINE_S) still caps the whole turn, so a retry that cannot finish in time is cut there,
# as a slow reply is.
CHAT_MODEL_RETRIES = 1


def build_chat_model(settings: Settings) -> BaseChatModel:
    # The model id is a Bedrock inference profile (with the "us." prefix). Creating the client does
    # not call AWS: credentials come from the EC2 IAM role.
    client = bedrock_runtime_client(
        settings.aws_region, settings.llm_timeout_s, retries=CHAT_MODEL_RETRIES
    )
    return ChatBedrockConverse(model=settings.chat_model_id, client=client)


def build_embeddings(settings: Settings) -> Embeddings:
    # Same as the chat model: the client is created here, and no call is made until one is needed.
    client = bedrock_runtime_client(settings.aws_region, settings.llm_timeout_s)
    return CohereEmbeddings(model_id=settings.embed_model_id, client=client)
