import pytest

from app.settings import Settings

SETTING_ENV_VARS = [
    "CHAT_MODEL_ID",
    "EMBED_MODEL_ID",
    "AWS_REGION",
    "IDLE_CAP_MINUTES",
    "JWT_SECRET",
    "INTERNAL_TOKEN",
    "LANGFUSE_PUBLIC_KEY",
    "LANGFUSE_SECRET_KEY",
    "LANGFUSE_HOST",
    "KNOWLEDGE_URL",
    "INSIGHT_URL",
]


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in SETTING_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_defaults_come_from_code():
    settings = Settings()

    assert settings.chat_model_id == "us.anthropic.claude-haiku-5-5"
    assert settings.embed_model_id == "amazon.titan-embed-text-v2:0"
    assert settings.aws_region == "us-east-1"
    assert settings.idle_cap_minutes == 3
    assert settings.knowledge_url == "http://knowledge-service:8000"
    assert settings.insight_url == "http://insight-service:8000"
    assert settings.langfuse_host == "https://cloud.langfuse.com"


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
        ("EMBED_MODEL_ID", "embed_model_id", "amazon.titan-embed-text-v2:0"),
        ("AWS_REGION", "aws_region", "us-east-1"),
        ("IDLE_CAP_MINUTES", "idle_cap_minutes", 3),
        ("LANGFUSE_HOST", "langfuse_host", "https://cloud.langfuse.com"),
        ("KNOWLEDGE_URL", "knowledge_url", "http://knowledge-service:8000"),
        ("INSIGHT_URL", "insight_url", "http://insight-service:8000"),
    ],
)
def test_empty_environment_value_counts_as_unset(monkeypatch, name, attribute, default):
    monkeypatch.setenv(name, "")

    assert getattr(Settings(), attribute) == default
