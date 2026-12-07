import pytest

from app.settings import Settings

SETTING_ENV_VARS = [
    "DATABASE_URL",
    "COOKIE_SECURE",
    "CHAT_MODEL_ID",
    "EMBED_MODEL_ID",
    "AWS_REGION",
    "IDLE_CAP_MINUTES",
    "WEEK_TIMEZONE",
    "JWT_SECRET",
    "INTERNAL_TOKEN",
    "LANGFUSE_PUBLIC_KEY",
    "LANGFUSE_SECRET_KEY",
    "LANGFUSE_HOST",
    "KNOWLEDGE_URL",
    "INSIGHT_URL",
    "SAFETY_CONTEXT_MESSAGES",
    "SAFETY_TIMEOUT_S",
    "CHECKIN_HELP_MAX",
    "CHECKIN_CAREFUL_MAX",
    "GUARDRAIL_ID",
    "GUARDRAIL_VERSION",
    "GUARDRAIL_TIMEOUT_S",
    "DEMO_PREMIUM_TOGGLE",
]


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in SETTING_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_defaults_come_from_code():
    settings = Settings()

    assert settings.chat_model_id == "us.anthropic.claude-haiku-5-5"
    assert settings.embed_model_id == "cohere.embed-multilingual-v3"
    assert settings.aws_region == "us-east-1"
    assert settings.idle_cap_minutes == 3
    assert settings.week_timezone == "Asia/Jerusalem"
    assert settings.knowledge_url == "http://knowledge-service:8000"
    assert settings.insight_url == "http://insight-service:8000"
    assert settings.langfuse_host == "https://cloud.langfuse.com"


def test_the_guardrail_defaults_are_the_one_created_in_aws():
    settings = Settings()

    assert settings.guardrail_id == "hbvww9glmw10"
    assert settings.guardrail_version == "1"
    assert settings.guardrail_timeout_s == 3.0


def test_database_and_cookie_defaults_come_from_code():
    settings = Settings()

    assert settings.database_url == "postgresql+psycopg://localhost:5432/wingmate"
    assert settings.cookie_secure is False  # the demo runs on plain HTTP


def test_cookie_secure_can_be_turned_on_from_the_environment(monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "true")

    assert Settings().cookie_secure is True


def test_the_demo_premium_switch_is_off_by_default_and_can_be_turned_on(monkeypatch):
    assert Settings().demo_premium_toggle is False

    monkeypatch.setenv("DEMO_PREMIUM_TOGGLE", "true")

    assert Settings().demo_premium_toggle is True


def test_secrets_default_to_empty_so_nothing_is_configured_by_accident():
    settings = Settings()

    assert settings.jwt_secret == ""
    assert settings.internal_token == ""
    assert settings.langfuse_public_key == ""
    assert settings.langfuse_secret_key == ""


def test_environment_overrides_defaults(monkeypatch):
    monkeypatch.setenv("CHAT_MODEL_ID", "us.anthropic.claude-sonnet-5-5")
    monkeypatch.setenv("IDLE_CAP_MINUTES", "5")
    monkeypatch.setenv("INTERNAL_TOKEN", "synthetic-token")

    settings = Settings()

    assert settings.chat_model_id == "us.anthropic.claude-sonnet-5-5"
    assert settings.idle_cap_minutes == 5
    assert settings.internal_token == "synthetic-token"


@pytest.mark.parametrize(
    ("name", "attribute", "default"),
    [
        ("CHAT_MODEL_ID", "chat_model_id", "us.anthropic.claude-haiku-5-5"),
        ("EMBED_MODEL_ID", "embed_model_id", "cohere.embed-multilingual-v3"),
        ("AWS_REGION", "aws_region", "us-east-1"),
        ("IDLE_CAP_MINUTES", "idle_cap_minutes", 3),
        ("WEEK_TIMEZONE", "week_timezone", "Asia/Jerusalem"),
        ("LANGFUSE_HOST", "langfuse_host", "https://cloud.langfuse.com"),
        ("KNOWLEDGE_URL", "knowledge_url", "http://knowledge-service:8000"),
        ("INSIGHT_URL", "insight_url", "http://insight-service:8000"),
        ("DATABASE_URL", "database_url", "postgresql+psycopg://localhost:5432/wingmate"),
        ("COOKIE_SECURE", "cookie_secure", False),
        ("SAFETY_CONTEXT_MESSAGES", "safety_context_messages", 6),
        ("SAFETY_TIMEOUT_S", "safety_timeout_s", 5.0),
        ("CHECKIN_HELP_MAX", "checkin_help_max", 3),
        ("CHECKIN_CAREFUL_MAX", "checkin_careful_max", 6),
    ],
)
def test_empty_environment_value_counts_as_unset(monkeypatch, name, attribute, default):
    monkeypatch.setenv(name, "")

    assert getattr(Settings(), attribute) == default
