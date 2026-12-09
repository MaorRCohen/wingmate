"""How emails leave insight-service: Amazon SES in production, a log line in log mode, and a list
in memory for tests and the fake mode.

The address is only ever a parameter here: it is never logged, and the body is never logged. A
failure is a MailError that names the exception type only, because the exception's own message
could contain the address.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

import boto3
from botocore.client import BaseClient
from botocore.config import Config

from app.settings import Settings

logger = logging.getLogger(__name__)


class MailError(Exception):
    """The email was not sent. The message is the exception type's name only."""


@dataclass(frozen=True)
class SentMail:
    to: str
    subject: str
    body_text: str
    body_html: str | None = None


class Mailer(Protocol):
    def send(
        self, *, to: str, subject: str, body_text: str, body_html: str | None = None
    ) -> None: ...


class SesMailer:
    """Sends one email through SES (the sesv2 SendEmail call): the text part, and the HTML part
    when there is one (email clients show the HTML and fall back to the text)."""

    def __init__(self, client: BaseClient, *, from_address: str) -> None:
        self._client = client
        self._from = from_address

    def send(self, *, to: str, subject: str, body_text: str, body_html: str | None = None) -> None:
        body: dict[str, Any] = {"Text": {"Data": body_text, "Charset": "UTF-8"}}
        if body_html is not None:
            body["Html"] = {"Data": body_html, "Charset": "UTF-8"}
        try:
            self._client.send_email(
                FromEmailAddress=self._from,
                Destination={"ToAddresses": [to]},
                Content={
                    "Simple": {
                        "Subject": {"Data": subject, "Charset": "UTF-8"},
                        "Body": body,
                    }
                },
            )
        except Exception as exc:
            raise MailError(type(exc).__name__) from exc


class LogMailer:
    """Log mode: writes that an email would have gone, with the lengths of its subject and body.
    The recipient is only checked for presence, the way SES refuses an empty one: the address and
    the text are never written."""

    def send(self, *, to: str, subject: str, body_text: str, body_html: str | None = None) -> None:
        if not to:
            raise MailError("EmptyRecipient")
        logger.info(
            "email not sent (MAIL_MODE=log): subject %d characters, body %d characters",
            len(subject),
            len(body_text) + len(body_html or ""),
        )


@dataclass
class MemoryMailer:
    """Fake mode and tests: keeps what would have been sent. A test can make it fail."""

    sent: list[SentMail] = field(default_factory=list)
    error: Exception | None = None

    def send(self, *, to: str, subject: str, body_text: str, body_html: str | None = None) -> None:
        if self.error is not None:
            raise self.error
        self.sent.append(SentMail(to=to, subject=subject, body_text=body_text, body_html=body_html))


def ses_client(region_name: str, timeout_s: float) -> BaseClient:
    """The SES client. No botocore retries: a failed send is retried by the heartbeat, once per
    pass, and a retry inside the call could send the same email twice."""
    return boto3.client(
        "sesv2",
        region_name=region_name,
        config=Config(
            connect_timeout=timeout_s,
            read_timeout=timeout_s,
            retries={"max_attempts": 0},
        ),
    )


def mailer_for(settings: Settings) -> Mailer:
    if settings.mail_mode == "ses":
        return SesMailer(
            ses_client(settings.aws_region, settings.mail_timeout_s),
            from_address=settings.mail_from,
        )
    if settings.mail_mode == "fake":
        return MemoryMailer()
    return LogMailer()
