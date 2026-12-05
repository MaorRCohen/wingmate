"""session-service entrypoint. Settings come from the environment (see .env.example)."""

from app.agent.llm import build_chat_model, build_embeddings
from app.clock import utc_now
from app.db import make_engine
from app.factory import SERVICE_NAME, create_session_app
from app.guardrail import build_guardrail
from app.insight_client import InsightClient
from app.knowledge_client import KnowledgeClient
from app.safety.classifier import BedrockClassifier, build_classifier_client
from app.settings import Settings
from app.tracing import Tracing

settings = Settings()
app = create_session_app(
    engine=make_engine(settings.database_url),
    settings=settings,
    clock=utc_now,
    insight=InsightClient(settings.insight_url),
    knowledge=KnowledgeClient(settings.knowledge_url),
    llm=build_chat_model(settings),
    embeddings=build_embeddings(settings),
    classifier=BedrockClassifier(
        build_classifier_client(settings),
        model_id=settings.chat_model_id,
        context_messages=settings.safety_context_messages,
    ),
    tracing=Tracing.from_settings(settings),
    guardrail=build_guardrail(settings),
)

__all__ = ["SERVICE_NAME", "app"]
