"""knowledge-service entrypoint. Settings come from the environment (see .env.example)."""

from app.db import database_url_from_env, make_engine
from app.embeddings import BedrockEmbeddingClient
from app.factory import SERVICE_NAME, create_knowledge_app

app = create_knowledge_app(
    engine=make_engine(database_url_from_env()),
    embedder=BedrockEmbeddingClient.from_env(),
)

__all__ = ["SERVICE_NAME", "app"]
