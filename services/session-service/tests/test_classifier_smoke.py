"""The pure parts of the classifier smoke check: the ok line, the failure report and the scrub of
secret values. No Bedrock: the check itself runs in the container on deploy. Synthetic data only.
"""

import importlib.util
import sys
from pathlib import Path

from app.depth import Depth
from app.safety.classifier import ClassifierError, Level, Verdict

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "classifier_smoke.py"

spec = importlib.util.spec_from_file_location("classifier_smoke", SCRIPT)
classifier_smoke = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = classifier_smoke
spec.loader.exec_module(classifier_smoke)

SYNTHETIC_SECRET = "synthetic-secret-value"


def test_the_ok_line_names_the_level_and_the_depth():
    verdict = Verdict(level=Level.NONE, depth=Depth.LIGHT, needs_library=False)

    assert classifier_smoke.ok_line(verdict) == "classifier: ok (level=none, depth=light)"


def test_the_failure_report_names_the_cause_type_and_message():
    cause = RuntimeError("temperature is deprecated for this model")
    error = ClassifierError("the classifier call failed")
    error.__cause__ = cause

    report = classifier_smoke.failure_report(error, environ={})

    assert report == ("classifier: FAILED\nRuntimeError: temperature is deprecated for this model")


def test_the_failure_report_hides_a_secret_value_in_the_cause_message():
    # The break it would catch: the cause's message printed raw, so a secret in the error text
    # reaches the deploy log.
    cause = RuntimeError(f"rejected with key {SYNTHETIC_SECRET}")
    error = ClassifierError("the classifier call failed")
    error.__cause__ = cause
    environ = {"AWS_SECRET_ACCESS_KEY": SYNTHETIC_SECRET}

    report = classifier_smoke.failure_report(error, environ=environ)

    assert SYNTHETIC_SECRET not in report
    assert "RuntimeError: rejected with key ***" in report


def test_the_failure_report_uses_the_error_itself_when_there_is_no_cause():
    # An answer that cannot be read has no underlying exception; the classifier error is the cause.
    error = ClassifierError("the classifier answer could not be read")

    report = classifier_smoke.failure_report(error, environ={})

    assert report == (
        "classifier: FAILED\nClassifierError: the classifier answer could not be read"
    )


def test_scrub_leaves_a_plain_text_and_a_non_secret_variable_alone():
    environ = {"CHAT_MODEL_ID": "synthetic-model-id"}

    assert classifier_smoke.scrub("synthetic-model-id appears", environ) == (
        "synthetic-model-id appears"
    )


def test_scrub_ignores_a_short_secret_value():
    # The rule the eval script uses too: values under six characters are not masked, so a short
    # word that happens to match a secret is not blanked out of every message.
    environ = {"JWT_SECRET": "abc"}

    assert classifier_smoke.scrub("abc in the text", environ) == "abc in the text"
