"""The chat model: Claude Haiku through Bedrock, via langchain-aws."""

from __future__ import annotations

from langchain_aws import ChatBedrockConverse
from langchain_core.language_models import BaseChatModel

from app.settings import Settings


def build_chat_model(settings: Settings) -> BaseChatModel:
    # The model id is a Bedrock inference profile (with the "us." prefix). Creating the client does
    # not call AWS: credentials come from the EC2 IAM role.
    return ChatBedrockConverse(model=settings.chat_model_id, region_name=settings.aws_region)
