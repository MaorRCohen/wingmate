"""The mailer: what goes to SES, what log mode writes, and the settings that pick one. No network:
the SES client is a mock. Synthetic data only (persona "Noa")."""

import logging
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.mailer import LogMailer, MailError, MemoryMailer, SesMailer, mailer_for
from app.settings import Settings

ADDRESS = "noa@example.com"  # synthetic
SUBJECT = "Wingmate"
BODY = "Synthetic body text for the mailer tests."


@pytest.fixture(autouse=True)
def no_mail_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MAIL_MODE", raising=False)
    monkeypatch.delenv("MAIL_FROM", raising=False)


def test_ses_gets_one_plain_text_email_from_the_sender():
    client = Mock()

    SesMailer(client, from_address="wingmate@example.com").send(
        to=ADDRESS, subject=SUBJECT, body_text=BODY
    )

    client.send_email.assert_called_once_with(
        FromEmailAddress="wingmate@example.com",
        Destination={"ToAddresses": [ADDRESS]},
        Content={
            "Simple": {
                "Subject": {"Data": SUBJECT, "Charset": "UTF-8"},
                "Body": {"Text": {"Data": BODY, "Charset": "UTF-8"}},
            }
        },
    )


def test_a_ses_failure_names_the_exception_type_and_not_the_address():
    client = Mock()
    client.send_email.side_effect = RuntimeError(f"rejected {ADDRESS}")
    mailer = SesMailer(client, from_address="wingmate@example.com")

    with pytest.raises(MailError) as caught:
        mailer.send(to=ADDRESS, subject=SUBJECT, body_text=BODY)

    assert str(caught.value) == "RuntimeError"
    assert ADDRESS not in str(caught.value)


def test_log_mode_says_an_email_would_have_gone_and_nothing_about_who_or_what(
    caplog: pytest.LogCaptureFixture,
):
    caplog.set_level(logging.INFO, logger="app.mailer")

    LogMailer().send(to=ADDRESS, subject=SUBJECT, body_text=BODY)

    assert "email not sent" in caplog.text
    assert f"subject {len(SUBJECT)} characters" in caplog.text
    assert f"body {len(BODY)} characters" in caplog.text
    assert ADDRESS not in caplog.text
    assert BODY not in caplog.text


def test_log_mode_refuses_an_empty_recipient_as_ses_would():
    with pytest.raises(MailError, match="EmptyRecipient"):
        LogMailer().send(to="", subject=SUBJECT, body_text=BODY)


def test_the_memory_mailer_keeps_what_it_was_asked_to_send():
    mailer = MemoryMailer()

    mailer.send(to=ADDRESS, subject=SUBJECT, body_text=BODY)

    (mail,) = mailer.sent
    assert (mail.to, mail.subject, mail.body_text) == (ADDRESS, SUBJECT, BODY)


def test_the_default_mode_is_log_and_sends_nothing():
    settings = Settings(_env_file=None)

    assert settings.mail_mode == "log"
    assert isinstance(mailer_for(settings), LogMailer)


def test_fake_mode_keeps_mail_in_memory():
    settings = Settings(_env_file=None, mail_mode="fake")

    assert isinstance(mailer_for(settings), MemoryMailer)


def test_ses_mode_uses_ses_from_the_sender_in_settings():
    settings = Settings(_env_file=None, mail_mode="ses", mail_from="wingmate@example.com")

    mailer = mailer_for(settings)

    assert isinstance(mailer, SesMailer)


def test_ses_mode_refuses_to_start_without_a_sender():
    with pytest.raises(ValidationError, match="MAIL_FROM must be set"):
        Settings(_env_file=None, mail_mode="ses")


def test_an_unknown_mail_mode_is_refused():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, mail_mode="smtp")


HTML = "<table><tr><td>Synthetic html body.</td></tr></table>"


def test_ses_sends_the_html_and_the_text_parts_together():
    client = Mock()

    SesMailer(client, from_address="wingmate@example.com").send(
        to=ADDRESS, subject=SUBJECT, body_text=BODY, body_html=HTML
    )

    body = client.send_email.call_args.kwargs["Content"]["Simple"]["Body"]
    assert body == {
        "Text": {"Data": BODY, "Charset": "UTF-8"},
        "Html": {"Data": HTML, "Charset": "UTF-8"},
    }


def test_the_memory_mailer_keeps_the_html_part():
    mailer = MemoryMailer()

    mailer.send(to=ADDRESS, subject=SUBJECT, body_text=BODY, body_html=HTML)

    assert mailer.sent[0].body_html == HTML


def test_log_mode_takes_an_html_part_and_logs_only_lengths(caplog: pytest.LogCaptureFixture):
    with caplog.at_level(logging.INFO):
        LogMailer().send(to=ADDRESS, subject=SUBJECT, body_text=BODY, body_html=HTML)

    assert ADDRESS not in caplog.text
    assert HTML not in caplog.text
