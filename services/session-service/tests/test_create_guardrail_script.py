"""scripts/create_guardrail.py: the request it builds, and what a rerun does.

boto3 is stubbed, so no AWS call is made. The script lives at the repository root, so the test
loads it from there.
"""

import importlib.util
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "create_guardrail.py"


def load_script() -> Any:
    spec = importlib.util.spec_from_file_location("create_guardrail", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


script = load_script()


class StubBedrock:
    """Stands in for the boto3 "bedrock" client. Records each call and answers from its state.

    `pages` are the pages of guardrails list_guardrails returns, in order, with a nextToken
    between them. `versions` are the versions list_guardrails returns for a guardrail id.
    """

    def __init__(
        self,
        pages: list[list[dict[str, str]]] | None = None,
        versions: list[dict[str, str]] | None = None,
    ) -> None:
        self.pages = pages if pages is not None else [[]]
        self.versions = versions or []
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def names_called(self) -> list[str]:
        return [name for name, _ in self.calls]

    def list_guardrails(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("list_guardrails", kwargs))
        if "guardrailIdentifier" in kwargs:
            return {"guardrails": self.versions}
        index = int(kwargs.get("nextToken", 0))
        page: dict[str, Any] = {"guardrails": self.pages[index]}
        if index + 1 < len(self.pages):
            page["nextToken"] = str(index + 1)
        return page

    def create_guardrail(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("create_guardrail", kwargs))
        return {"guardrailId": "synthetic-guardrail-id", "version": "DRAFT"}

    def get_guardrail(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("get_guardrail", kwargs))
        return {"status": "READY"}

    def create_guardrail_version(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("create_guardrail_version", kwargs))
        return {"guardrailId": kwargs["guardrailIdentifier"], "version": "1"}


@pytest.fixture
def region(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    return "us-east-1"


def use_stub(monkeypatch: pytest.MonkeyPatch, stub: StubBedrock) -> list[tuple[str, str]]:
    """Makes boto3.client return the stub. Returns the (service, region) the script asked for."""
    asked: list[tuple[str, str]] = []

    def client(service: str, region_name: str | None = None, **_: Any) -> StubBedrock:
        asked.append((service, region_name or ""))
        return stub

    monkeypatch.setattr(script.boto3, "client", client)
    return asked


def test_the_only_content_filter_is_prompt_attack_at_high_input_and_no_output():
    filters = script.build_request()["contentPolicyConfig"]["filtersConfig"]

    assert filters == [{"type": "PROMPT_ATTACK", "inputStrength": "HIGH", "outputStrength": "NONE"}]


def test_the_two_denied_topics_are_checked_on_the_reply_only():
    topics = script.build_request()["topicPolicyConfig"]["topicsConfig"]

    assert [topic["name"] for topic in topics] == ["Diagnosis", "Medication"]
    for topic in topics:
        assert topic["type"] == "DENY"
        assert topic["inputAction"] == "NONE"
        assert topic["outputAction"] == "BLOCK"
        assert 1 <= len(topic["definition"]) <= 200
        assert len(topic["examples"]) == 3
        assert all(1 <= len(example) <= 100 for example in topic["examples"])


def test_both_policies_use_the_standard_tier_with_the_us_guardrail_profile():
    request = script.build_request()

    assert request["topicPolicyConfig"]["tierConfig"] == {"tierName": "STANDARD"}
    assert request["contentPolicyConfig"]["tierConfig"] == {"tierName": "STANDARD"}
    assert request["crossRegionConfig"] == {"guardrailProfileIdentifier": "us.guardrail.v1:0"}


def test_the_guardrail_has_the_fixed_name():
    assert script.build_request()["name"] == "wingmate-guardrail"


def test_a_new_guardrail_is_created_versioned_and_its_ids_printed(
    monkeypatch: pytest.MonkeyPatch, region: str, capsys: pytest.CaptureFixture[str]
):
    stub = StubBedrock(pages=[[]])
    asked = use_stub(monkeypatch, stub)

    assert script.main() == 0

    assert asked == [("bedrock", region)]
    assert stub.names_called() == [
        "list_guardrails",
        "create_guardrail",
        "get_guardrail",
        "create_guardrail_version",
    ]
    assert stub.calls[1] == ("create_guardrail", script.build_request())
    out = capsys.readouterr().out
    assert "GUARDRAIL_ID=synthetic-guardrail-id" in out
    assert "GUARDRAIL_VERSION=1" in out


def test_a_rerun_prints_the_existing_id_and_the_latest_version_and_creates_nothing(
    monkeypatch: pytest.MonkeyPatch, region: str, capsys: pytest.CaptureFixture[str]
):
    existing = {"id": "existing-guardrail-id", "name": "wingmate-guardrail", "version": "DRAFT"}
    stub = StubBedrock(
        pages=[[{"id": "other-id", "name": "other", "version": "DRAFT"}], [existing]],
        versions=[
            {"id": "existing-guardrail-id", "version": "DRAFT"},
            {"id": "existing-guardrail-id", "version": "2"},
            {"id": "existing-guardrail-id", "version": "1"},
        ],
    )
    use_stub(monkeypatch, stub)

    assert script.main() == 0

    assert "create_guardrail" not in stub.names_called()
    assert "create_guardrail_version" not in stub.names_called()
    out = capsys.readouterr().out
    assert "GUARDRAIL_ID=existing-guardrail-id" in out
    assert "GUARDRAIL_VERSION=2" in out


def test_a_rerun_without_a_numbered_version_makes_one_and_still_creates_no_guardrail(
    monkeypatch: pytest.MonkeyPatch, region: str, capsys: pytest.CaptureFixture[str]
):
    existing = {"id": "existing-guardrail-id", "name": "wingmate-guardrail", "version": "DRAFT"}
    stub = StubBedrock(pages=[[existing]], versions=[{"version": "DRAFT"}])
    use_stub(monkeypatch, stub)

    assert script.main() == 0

    assert "create_guardrail" not in stub.names_called()
    assert ("create_guardrail_version", {
        "guardrailIdentifier": "existing-guardrail-id",
        "description": script.VERSION_DESCRIPTION,
    }) in stub.calls
    assert "GUARDRAIL_VERSION=1" in capsys.readouterr().out


def test_without_a_region_nothing_is_called(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    monkeypatch.delenv("AWS_REGION", raising=False)

    def no_client(*_: Any, **__: Any) -> None:
        raise AssertionError("no AWS client may be made without a region")

    monkeypatch.setattr(script.boto3, "client", no_client)

    assert script.main() == 1
    assert "AWS_REGION" in capsys.readouterr().err
