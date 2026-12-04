"""The chat model and the embedding model: Bedrock models, via langchain-aws."""

from __future__ import annotations

from langchain_aws import BedrockEmbeddings, ChatBedrockConverse
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

from app.settings import Settings


def build_chat_model(settings: Settings) -> BaseChatModel:
    # The model id is a Bedrock inference profile (with the "us." prefix). Creating the client does
    # not call AWS: credentials come from the EC2 IAM role.
    return ChatBedrockConverse(model=settings.chat_model_id, region_name=settings.aws_region)


def build_embeddings(settings: Settings) -> Embeddings:
    # Same as the chat model: the client is created here, and no call is made until one is needed.
    return BedrockEmbeddings(model_id=settings.embed_model_id, region_name=settings.aws_region)
