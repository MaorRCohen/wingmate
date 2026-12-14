"""Load test against a live Wingmate server: 8 synthetic accounts, 3 chat messages each, together.

Run from the repository root with the httpx version the services pin (0.29.0):

    python scripts/load_test.py --base-url http://HOST:8000 --out docs/load-test-2026-12-14.md

Steps:
  1. Sign up loadtest-1@example.com .. loadtest-8@example.com. Signup records the Terms and the 18+
     consent. The questionnaire is not needed to chat, so it is not filled in.
  2. Start one part per account.
  3. Send 3 neutral messages per account: 24 /chat requests released at the same moment.
  4. Delete every account this run created (DELETE /me with its own password), in a finally block,
     even when an earlier step failed.

Passwords are random per run and kept in memory only: never printed, logged or saved. Only the 8
addresses above are used. An address that already existed (signup answers 409) is left alone.

Exit status: 0 when setup finished and every account this run created was deleted; 1 otherwise.
"""

from __future__ import annotations

import argparse
import asyncio
import secrets
import statistics
import sys
import time
from collections import Counter
from collections.abc import Awaitable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import httpx

ACCOUNTS = tuple(f"loadtest-{n}@example.com" for n in range(1, 9))
MESSAGES = (
    "שלום, מה נשמע היום?",
    "היום יש לי יום רגוע, בלי הרבה תוכניות.",
    "קפה בבוקר זה תמיד כיף.",
)
BIRTH_DATE = "1990-05-01"  # an adult, synthetic
REQUEST_TIMEOUT_S = 60.0  # the server gives up a chat at 25 s; leave room for the answer to arrive
DELETE_ATTEMPTS = 5
DELETE_WAIT_S = 5.0
MODEL_BUSY = "model_busy"
DELETED = "deleted"
NOT_CREATED = "not created by this run (it already existed); left alone"


@dataclass(frozen=True)
class ChatResult:
    account: str
    latency_s: float
    status: int | None  # None: no answer at all (timeout, connection error)
    error_code: str | None  # the API's error code; the exception's name when there was no answer


@dataclass(frozen=True)
class Summary:
    requests: int
    ok: int
    model_busy: int
    other_errors: int
    median_s: float
    p95_s: float
    max_s: float


def median(values: list[float]) -> float:
    return statistics.median(values)


def p95(values: list[float]) -> float:
    """The 95th percentile by the nearest-rank method: the value at rank ceil(0.95 * n)."""
    if not values:
        raise ValueError("p95 needs at least one value")
    ordered = sorted(values)
    rank = -(-95 * len(ordered) // 100)  # ceil(0.95 * n), in whole numbers: no float rounding
    return ordered[rank - 1]


def summarize(results: list[ChatResult]) -> Summary:
    latencies = [r.latency_s for r in results]
    ok = sum(1 for r in results if r.status is not None and 200 <= r.status < 300)
    model_busy = sum(1 for r in results if r.status == 503 and r.error_code == MODEL_BUSY)
    return Summary(
        requests=len(results),
        ok=ok,
        model_busy=model_busy,
        other_errors=len(results) - ok - model_busy,
        median_s=median(latencies),
        p95_s=p95(latencies),
        max_s=max(latencies),
    )


@dataclass
class Account:
    email: str
    password: str  # random for this run; in memory only
    client: httpx.AsyncClient
    maybe_created: bool = False  # signup was sent, so the account may exist and must be deleted
    part_id: str | None = None


@dataclass
class RunReport:
    terms_version: str = ""
    setup_error: str | None = None
    results: list[ChatResult] = field(default_factory=list)
    cleanup: dict[str, str] = field(default_factory=dict)  # email -> "deleted" or why not


class SetupError(Exception):
    """Setup could not finish. The message names an account and an answer, never a password."""


async def _all[T](awaitables: list[Awaitable[T]]) -> list[T]:
    """Waits for every awaitable, even when one fails, then raises the first failure."""
    results = await asyncio.gather(*awaitables, return_exceptions=True)
    for result in results:
        if isinstance(result, BaseException):
            raise result
    return results


async def _sign_up(account: Account) -> None:
    # Set before sending: if the answer is lost, the account may still exist and must be deleted.
    account.maybe_created = True
    response = await account.client.post(
        "/auth/signup",
        json={
            "email": account.email,
            "password": account.password,
            "birth_date": BIRTH_DATE,
            "confirm_18": True,
            "consent": True,  # accepting the Terms
            "reminder_consent": False,
        },
    )
    if response.status_code == 409:
        account.maybe_created = False  # it was there before this run: not ours, not touched
        raise SetupError(f"{account.email} already exists; left alone. Remove it, then rerun.")
    if response.status_code != 201:
        raise SetupError(f"signup for {account.email} answered {response.status_code}")


async def _start_part(account: Account) -> None:
    response = await account.client.post("/parts")
    if response.status_code not in (200, 201):
        raise SetupError(f"starting a part for {account.email} answered {response.status_code}")
    account.part_id = response.json()["id"]


async def _set_up(account: Account) -> None:
    await _sign_up(account)
    await _start_part(account)


def _error_code(response: httpx.Response) -> str:
    try:
        return str(response.json()["error"]["code"])
    except (ValueError, KeyError, TypeError):
        return "unreadable_error"


async def _send(account: Account, text: str) -> ChatResult:
    started = time.perf_counter()
    try:
        response = await account.client.post(
            "/chat", json={"part_id": account.part_id, "message": text}
        )
    except httpx.HTTPError as exc:
        return ChatResult(account.email, time.perf_counter() - started, None, type(exc).__name__)
    latency = time.perf_counter() - started
    if response.is_success:
        return ChatResult(account.email, latency, response.status_code, None)
    return ChatResult(account.email, latency, response.status_code, _error_code(response))


async def _chat_phase(accounts: list[Account]) -> list[ChatResult]:
    go = asyncio.Event()

    async def send_when_go(account: Account, text: str) -> ChatResult:
        await go.wait()
        return await _send(account, text)

    tasks = [
        asyncio.create_task(send_when_go(account, text))
        for account in accounts
        for text in MESSAGES
    ]
    await asyncio.sleep(0)  # every request is now waiting on `go`
    go.set()  # all 24 requests are released together
    return await _all(tasks)


async def _delete(account: Account) -> str:
    """Logs in with the account's own password, then deletes it. A 503 or 409 is retried: the API
    says a DELETE /me is safe to send again after a 503."""
    last = "no answer"
    for _ in range(DELETE_ATTEMPTS):
        try:
            login = await account.client.post(
                "/auth/login", json={"email": account.email, "password": account.password}
            )
            if login.status_code != 200:
                return f"not deleted: login answered {login.status_code}"
            deleted = await account.client.request(
                "DELETE", "/me", json={"password": account.password}
            )
            if deleted.status_code == 204:
                return DELETED
            if deleted.status_code not in (409, 503):
                return f"not deleted: DELETE /me answered {deleted.status_code}"
            last = f"DELETE /me answered {deleted.status_code}"
        except httpx.HTTPError as exc:
            last = f"no answer ({type(exc).__name__})"
        await asyncio.sleep(DELETE_WAIT_S)
    return f"not deleted: {last}"


async def _clean_up(account: Account) -> str:
    if not account.maybe_created:
        return NOT_CREATED
    try:
        return await _delete(account)
    except Exception as exc:  # cleanup must not stop the others or hide the run's own result
        return f"not deleted: {type(exc).__name__}"


async def run_load_test(base_url: str) -> RunReport:
    async with httpx.AsyncClient(base_url=base_url, timeout=REQUEST_TIMEOUT_S) as probe:
        terms = await probe.get("/terms")
        terms.raise_for_status()
        report = RunReport(terms_version=terms.json()["version"])

    accounts = [
        Account(
            email=email,
            password=secrets.token_urlsafe(24),
            client=httpx.AsyncClient(base_url=base_url, timeout=REQUEST_TIMEOUT_S),
        )
        for email in ACCOUNTS
    ]
    try:
        try:
            await _all([_set_up(account) for account in accounts])
        except SetupError as exc:
            report.setup_error = str(exc)
        else:
            report.results = await _chat_phase(accounts)
    finally:
        outcomes = await asyncio.gather(*(_clean_up(account) for account in accounts))
        report.cleanup = {a.email: outcome for a, outcome in zip(accounts, outcomes, strict=True)}
        await asyncio.gather(*(account.client.aclose() for account in accounts))
    return report


def _status_label(result: ChatResult) -> str:
    if result.status is None:
        return f"no answer ({result.error_code})"
    if 200 <= result.status < 300:
        return str(result.status)
    return f"{result.status} {result.error_code}"


def _succeeded(report: RunReport) -> bool:
    return report.setup_error is None and all(
        outcome in (DELETED, NOT_CREATED) for outcome in report.cleanup.values()
    )


def render_markdown(report: RunReport, started: datetime) -> str:
    created = [e for e, outcome in report.cleanup.items() if outcome != NOT_CREATED]
    deleted = [e for e in created if report.cleanup[e] == DELETED]
    lines = [
        f"# Load test, {started:%Y-%m-%d}",
        "",
        f"Run started {started:%Y-%m-%d %H:%M} UTC with `scripts/load_test.py`.",
        "",
        "## Setup",
        "",
        "- Target: the live EC2 demo server over plain HTTP (its address is not recorded here).",
        f"- Accounts: {ACCOUNTS[0]} to {ACCOUNTS[-1]}, all synthetic.",
        f"- Signup: one request per account, with the Terms (version {report.terms_version}) "
        "accepted and the 18+ confirmation recorded. The questionnaire is not needed to chat, "
        "so it was skipped.",
        "- One part started per account, then 3 messages per account.",
        "- Messages: three neutral everyday messages in Hebrew, with no risk words.",
        "- Passwords: random per run, held in memory only, never printed or saved.",
        "- Timing: seconds from sending a /chat request to receiving the whole answer. Every "
        "/chat request counts, including the ones that failed.",
        f"- Cleanup: {len(deleted)} of {len(created)} accounts created by this run deleted "
        "(DELETE /me with each account's own password), in a finally block.",
        "",
    ]
    if report.setup_error:
        lines += [
            "## Result",
            "",
            f"Setup did not finish: {report.setup_error}. No chat requests were sent.",
            "",
        ]
    else:
        s = summarize(report.results)
        counts = Counter(_status_label(r) for r in report.results)
        lines += [
            "## Results",
            "",
            "| Metric | Value |",
            "|---|---|",
            f"| Requests | {s.requests} |",
            f"| Median | {s.median_s:.2f} s |",
            f"| p95 | {s.p95_s:.2f} s |",
            f"| Max | {s.max_s:.2f} s |",
            f"| 503 model_busy | {s.model_busy} |",
            f"| Other errors | {s.other_errors} |",
            "",
            "Answers:",
            "",
            "| Answer | Count |",
            "|---|---|",
            *(f"| {answer} | {count} |" for answer, count in sorted(counts.items())),
            "",
        ]
    lines += ["## Accounts", "", "| Account | Cleanup |", "|---|---|"]
    lines += [f"| {email} | {outcome} |" for email, outcome in report.cleanup.items()]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Load test: 8 synthetic accounts, 3 chat messages each, all at once."
    )
    parser.add_argument("--base-url", required=True, help="server root, e.g. http://HOST:8000")
    parser.add_argument("--out", type=Path, help="also write the markdown summary to this file")
    args = parser.parse_args(argv)

    started = datetime.now(UTC)
    report = asyncio.run(run_load_test(args.base_url.rstrip("/")))
    text = render_markdown(report, started)
    print(text)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    return 0 if _succeeded(report) else 1


if __name__ == "__main__":
    sys.exit(main())
