"""session-service settings. Defaults live here in code; environment variables override them.

An empty environment value counts as unset, so a blank line in .env keeps the default.
Secrets have no default: an empty value means "not configured".
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict
from wingmate_common.embeddings import DEFAULT_EMBED_MODEL_ID


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True)

    # Bedrock inference profile ids. The bare id without the "us." prefix fails.
    chat_model_id: str = "us.anthropic.claude-haiku-5-5"
    # Cohere Embed multilingual v3 (Hebrew). Stored with each memory, so a change is detected.
    embed_model_id: str = DEFAULT_EMBED_MODEL_ID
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

    # Research floor: a research card is used only when its raw similarity to the message is at
    # least this. Design default: chosen from the negatives and the eval set, with the margin below.
    research_min_relevance: float = 0.5
    # Memory floor: a memory is used only when its similarity to the message is at least this. Kept
    # apart from the research floor, so changing research does not change what the user's memories
    # bring into a reply.
    min_relevance: float = 0.3
    # Research safety net: a card is kept only when its score is within this of the best card's
    # score (at most 3 are used). Design default: chosen from the eval set, with the floor above.
    research_margin: float = 0.05
    # Memory: a new fact replaces an existing memory of the same kind when their similarity is at
    # least this. Design default: a clinician reviews it before launch.
    memory_replace_similarity: float = 0.9
    # Added to a research card's similarity to rank it: score = similarity + this bonus for its
    # evidence_level (high, medium, low). The threshold stays on the raw similarity. Design
    # defaults: a clinician reviews them before launch.
    evidence_bonus: dict[str, float] = {"high": 0.04, "medium": 0.02, "low": 0.0}

    # Postgres for the session schema. Compose sets DATABASE_URL to the postgres service.
    database_url: str = "postgresql+psycopg://localhost:5432/wingmate"
    # Secure cookies need HTTPS. The demo runs on plain HTTP, so this stays off by default.
    cookie_secure: bool = False
    # The demo Premium switch: when true, PATCH /me/preferences may set is_premium. Off by default:
    # there is no payment behind Premium, so a demo turns this on on purpose.
    demo_premium_toggle: bool = False
    # The web UI's static build (services/web/dist, copied into the image). It is served only when
    # this folder exists, so a local run without a build serves the API alone.
    web_dist_dir: str = "/app/session-service/web"

    jwt_secret: str = ""
    internal_token: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    # Compose service names and the port every service listens on.
    knowledge_url: str = "http://knowledge-service:8000"
    insight_url: str = "http://insight-service:8000"
    # The first message of a part waits this long at most for the next-talk context. A failure or
    # a slow answer means the talk goes on without it.
    insight_latest_timeout_s: float = 2.0
    # The journey page waits this long for insight-service. A slower answer shows the weeks
    # without their feelings, topics and task.
    insight_journey_timeout_s: float = 3.0

    # Account delete: each other service must answer within this many seconds, or the delete waits.
    delete_timeout_s: float = 10.0
    # After a successful delete, a second sweep runs this many seconds later. It clears what a
    # request still in flight wrote after the wipe.
    delete_sweep_delay_s: float = 30.0
