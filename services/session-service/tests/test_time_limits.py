"""Hard time limits: Bedrock calls give up at LLM_TIMEOUT_S with no retry, and the app refuses to
start unless every chat ends before the account delete's second sweep. No network: no AWS call is
made, the clients are only built and inspected. Synthetic persona "Noa" only.
"""

import logging

import pytest

from app.agent.llm import build_chat_model, build_embeddings
from app.factory import create_session_app
from app.safety.classifier import build_classifier_client
from app.settings import Settings
from fakes import FakeChatModel, FakeClassifier, FakeEmbeddings, FakeKnowledge
from helpers import TEST_JWT_SECRET


def test_the_time_limit_defaults_are_twenty_and_twenty_five_seconds():
    settings = Settings()

    assert settings.llm_timeout_s == 20.0
    assert settings.chat_deadline_s == 25.0
    assert settings.chat_deadline_s < settings.delete_sweep_delay_s


@pytest.mark.parametrize("deadline_s", [30.0, 31.0])
def test_the_app_refuses_to_start_when_the_chat_deadline_reaches_the_sweep_delay(
    engine, clock, insight, caplog, deadline_s: float
):
    settings = Settings(jwt_secret=TEST_JWT_SECRET, chat_deadline_s=deadline_s)

    with caplog.at_level(logging.ERROR), pytest.raises(RuntimeError, match="CHAT_DEADLINE_S"):
        create_session_app(
            engine=engine,
            settings=settings,
            clock=clock,
            insight=insight,
            knowledge=FakeKnowledge(),
            llm=FakeChatModel(),
            classifier=FakeClassifier(),
            embeddings=FakeEmbeddings(),
        )
    assert "refusing to start" in caplog.text
    assert "DELETE_SWEEP_DELAY_S" in caplog.text


def test_the_app_starts_when_the_chat_deadline_is_just_below_the_sweep_delay(
    engine, clock, insight
):
    settings = Settings(jwt_secret=TEST_JWT_SECRET, chat_deadline_s=29.9)

    app = create_session_app(
        engine=engine,
        settings=settings,
        clock=clock,
        insight=insight,
        knowledge=FakeKnowledge(),
        llm=FakeChatModel(),
        classifier=FakeClassifier(),
        embeddings=FakeEmbeddings(),
    )

    assert app.state.graph_pool is not None


def test_the_chat_model_and_the_embeddings_read_time_out_at_llm_timeout():
    settings = Settings(llm_timeout_s=7.0)

    for model in (build_chat_model(settings), build_embeddings(settings)):
        config = model.client.meta.config
        assert config.read_timeout == 7.0
        assert config.connect_timeout == 7.0


def test_the_chat_model_retries_once_and_the_embeddings_make_one_attempt():
    settings = Settings(llm_timeout_s=7.0)

    chat_config = build_chat_model(settings).client.meta.config
    embed_config = build_embeddings(settings).client.meta.config

    assert chat_config.retries["total_max_attempts"] == 2  # one try, one retry
    assert embed_config.retries["total_max_attempts"] == 1  # one attempt, no retry


def test_the_safety_classifier_keeps_its_own_short_timeout():
    client = build_classifier_client(Settings(safety_timeout_s=5.0))

    assert client.meta.config.read_timeout == 5.0
    assert client.meta.config.retries["total_max_attempts"] == 1  # one attempt, no retry
