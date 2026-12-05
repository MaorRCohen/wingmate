"""session-service settings. Defaults live here in code; environment variables override them.

An empty environment value counts as unset, so a blank line in .env keeps the default.
Secrets have no default: an empty value means "not configured".
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True)

    # Bedrock inference profile ids. The bare id without the "us." prefix fails.
    chat_model_id: str = "us.anthropic.claude-haiku-5-5"
    embed_model_id: str = "amazon.titan-embed-text-v2:0"
    aws_region: str = "us-east-1"
    idle_cap_minutes: int = 3
    # The weekly reset is counted in this zone: each week starts at 00:00 on the signup weekday.
    week_timezone: str = "Asia/Jerusalem"

    # Bedrock: each chat-model and embedding call gives up after this many seconds, with no
    # automatic retry. The one citation retry in a reply is our own. The safety classifier keeps
    # SAFETY_TIMEOUT_S: its fail-safe path must answer well before the chat deadline.
    llm_timeout_s: float = 20.0
    # The whole /chat request. Past it, the reply is not written and the client gets a 503.
    chat_deadline_s: float = 25.0

    # Safety: the classifier reads the message with this many recent messages before it.
    safety_context_messages: int = 6
    # The classifier call gives up after this many seconds. A failure takes the fail-safe path.
    safety_timeout_s: float = 5.0
    # Check-in scores: 0 to checkin_help_max keep the help screen, up to checkin_careful_max turn on
    # careful mode, and anything above that is normal. Design defaults: a clinician sets them.
    checkin_help_max: int = 3
    checkin_careful_max: int = 6

    # Bedrock Guardrail, an extra layer on top of the safety node: the guardrail created in AWS by
    # scripts/create_guardrail.py. The id and version are not secrets, so they are code defaults.
    # Both or neither: an id without a version refuses to start. Empty = off. Tests override both
    # to empty. Each ApplyGuardrail call gives up at GUARDRAIL_TIMEOUT_S and then the turn continues
    # (fail open).
    guardrail_id: str = "hbvww9glmw10"
    guardrail_version: str = "1"
    guardrail_timeout_s: float = 3.0

    # Retrieval: a research result or a memory is used only when its similarity to the message is at
    # least this.
    min_relevance: float = 0.3
    # Memory: a new fact replaces an existing memory of the same kind when their similarity is at
    # least this. Design default: a clinician reviews it before launch.
    memory_replace_similarity: float = 0.9
    # Evidence order, the level of each card as knowledge-service sends it. Relevance comes first:
    # the weight only breaks ties between cards in the same relevance band (EVIDENCE_TIE_BAND).
    # The values are the existing weights of the closest study types: high = meta-analysis,
    # medium = observational, low = expert opinion. A clinician reviews them before launch.
    evidence_weights: dict[str, float] = {
        "high": 1.0,
        "medium": 0.6,
        "low": 0.4,
    }
    # Relevance bands. Two cards whose similarities fall in the same band of this width are "similar
    # relevance", and then the evidence order decides. A card one band higher always ranks first.
    # Design default: a clinician reviews it before launch.
    evidence_tie_band: float = 0.05

    # Postgres for the session schema. Compose sets DATABASE_URL to the postgres service.
    database_url: str = "postgresql+psycopg://localhost:5432/wingmate"
    # Secure cookies need HTTPS. The demo runs on plain HTTP, so this stays off by default.
    cookie_secure: bool = False

    jwt_secret: str = ""
    internal_token: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    # Compose service names and the port every service listens on.
    knowledge_url: str = "http://knowledge-service:8000"
    insight_url: str = "http://insight-service:8000"

    # Account delete: each other service must answer within this many seconds, or the delete waits.
    delete_timeout_s: float = 10.0
    # After a successful delete, a second sweep runs this many seconds later. It clears what a
    # request still in flight wrote after the wipe.
    delete_sweep_delay_s: float = 30.0
