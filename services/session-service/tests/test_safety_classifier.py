"""The Bedrock classifier, using the real boto3 client with botocore's Stubber in place of AWS.

Stubber checks each request against the real Converse API shape and returns the canned answer,
so nothing reaches the network. Each test names the break it would catch.
"""

import pytest
from botocore.stub import Stubber

from app.depth import Depth
from app.listening import Reaction, Slot
from app.safety.classifier import (
    MAX_OUTPUT_TOKENS,
    SYSTEM_PROMPT,
    TOOL_CONFIG,
    TOOL_NAME,
    BedrockClassifier,
    ClassifierError,
    Level,
    Turn,
    build_classifier_client,
)
from app.settings import Settings


def _answer(
    level: str,
    depth: str | None = "deep",
    needs_library: object = True,
    extra: dict | None = None,
) -> dict:
    """A Converse reply in the shape Bedrock returns when the model calls the level tool. A None
    depth or needs_library leaves that field out of the answer. extra fields are added as given."""
    tool_input: dict = {"level": level}
    if depth is not None:
        tool_input["depth"] = depth
    if needs_library is not None:
        tool_input["needs_library"] = needs_library
    tool_input.update(extra or {})
    return {
        "output": {
            "message": {
                "role": "assistant",
                "content": [
                    {
                        "toolUse": {
                            "toolUseId": "tool-1",
                            "name": TOOL_NAME,
                            "input": tool_input,
                        }
                    }
                ],
            }
        },
        "stopReason": "tool_use",
        "usage": {"inputTokens": 180, "outputTokens": 12, "totalTokens": 192},
        "metrics": {"latencyMs": 240},
    }


def _client_and_requests(settings: Settings):
    """A real boto3 client, plus the list that records each request's parameters."""
    client = build_classifier_client(settings)
    requests: list[dict] = []
    client.meta.events.register(
        "before-parameter-build.bedrock-runtime.Converse",
        lambda params, **_: requests.append(params),
    )
    return client, requests


def _classifier(client, settings: Settings) -> BedrockClassifier:
    return BedrockClassifier(
        client,
        model_id=settings.chat_model_id,
        context_messages=settings.safety_context_messages,
    )


def test_the_level_is_read_from_the_forced_tool_answer():
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, _ = _client_and_requests(settings)

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("history"))
        verdict = _classifier(client, settings).classify("Noa message", [])
        stubber.assert_no_pending_responses()

    assert verdict.level is Level.HISTORY
    assert verdict.depth is Depth.DEEP
    assert verdict.needs_library is True


def test_the_request_names_the_configured_model_and_forces_the_level_tool():
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, requests = _client_and_requests(settings)

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("none"))
        _classifier(client, settings).classify("Noa message", [])

    assert requests[0]["modelId"] == "synthetic-chat-model"
    assert requests[0]["toolConfig"]["toolChoice"] == {"tool": {"name": TOOL_NAME}}


def test_only_the_last_six_turns_go_to_the_model_with_the_message():
    settings = Settings(chat_model_id="synthetic-chat-model", safety_context_messages=6)
    client, requests = _client_and_requests(settings)
    turns = [Turn("user", f"earlier turn {n}") for n in range(1, 9)]

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("none"))
        _classifier(client, settings).classify("Noa's current message", turns)

    text = requests[0]["messages"][0]["content"][0]["text"]
    assert "earlier turn 3" in text
    assert "earlier turn 8" in text
    assert "earlier turn 1" not in text
    assert "earlier turn 2" not in text
    assert "Noa's current message" in text


def test_an_unknown_level_is_a_classifier_error():
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, _ = _client_and_requests(settings)

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("maybe"))
        classifier = _classifier(client, settings)
        with pytest.raises(ClassifierError):
            classifier.classify("Noa message", [])


def test_a_reply_without_the_tool_answer_is_a_classifier_error():
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, _ = _client_and_requests(settings)
    reply = {
        "output": {"message": {"role": "assistant", "content": [{"text": "I think none."}]}},
        "stopReason": "end_turn",
        "usage": {"inputTokens": 180, "outputTokens": 4, "totalTokens": 184},
        "metrics": {"latencyMs": 210},
    }

    with Stubber(client) as stubber:
        stubber.add_response("converse", reply)
        classifier = _classifier(client, settings)
        with pytest.raises(ClassifierError):
            classifier.classify("Noa message", [])


def test_a_failed_call_is_a_classifier_error():
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, _ = _client_and_requests(settings)

    with Stubber(client) as stubber:
        stubber.add_client_error(
            "converse", service_error_code="ThrottlingException", http_status_code=429
        )
        classifier = _classifier(client, settings)
        with pytest.raises(ClassifierError):
            classifier.classify("Noa message", [])


def test_the_safety_timeout_bounds_each_call_with_no_retry():
    client = build_classifier_client(Settings(safety_timeout_s=2))

    assert client.meta.config.read_timeout == 2
    assert client.meta.config.connect_timeout == 2
    # botocore stores the retry setting normalized: one total attempt means no retry.
    assert client.meta.config.retries["total_max_attempts"] == 1


@pytest.mark.parametrize(
    ("depth", "expected"),
    [
        ("light", Depth.LIGHT),
        ("deep", Depth.DEEP),
        (None, Depth.DEEP),
        ("coach", Depth.DEEP),
    ],
)
def test_the_depth_is_read_from_the_answer_and_an_unclear_one_is_deep(depth, expected):
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, _ = _client_and_requests(settings)

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("none", depth))
        verdict = _classifier(client, settings).classify("Noa message", [])
        stubber.assert_no_pending_responses()

    assert verdict.depth is expected
    assert verdict.level is Level.NONE  # the level is read as before


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (True, True),
        (False, False),
        (None, True),  # left out: the library is needed, the safer reading
        ("false", True),  # not a boolean: the same
    ],
)
def test_needs_library_is_read_from_the_answer_and_an_unclear_one_is_true(answer, expected):
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, _ = _client_and_requests(settings)

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("none", "light", answer))
        verdict = _classifier(client, settings).classify("Noa message", [])
        stubber.assert_no_pending_responses()

    assert verdict.needs_library is expected
    assert verdict.level is Level.NONE


def test_the_tool_asks_for_level_depth_and_needs_library_and_all_are_required():
    schema = TOOL_CONFIG["tools"][0]["toolSpec"]["inputSchema"]["json"]

    assert set(schema["required"]) == {"level", "depth", "needs_library", "slots", "reaction"}
    assert schema["properties"]["depth"]["enum"] == ["light", "deep"]
    assert schema["properties"]["needs_library"]["type"] == "boolean"


def test_the_tool_offers_the_three_slots_once_each_and_the_three_reactions():
    schema = TOOL_CONFIG["tools"][0]["toolSpec"]["inputSchema"]["json"]

    assert schema["properties"]["slots"]["items"]["enum"] == ["what", "feel", "need"]
    assert schema["properties"]["slots"]["uniqueItems"] is True
    assert schema["properties"]["reaction"]["enum"] == ["none", "wants_help", "no_help"]


def test_the_slots_and_the_reaction_are_read_from_the_answer():
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, _ = _client_and_requests(settings)
    extra = {"slots": ["what", "need"], "reaction": "wants_help"}

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("none", extra=extra))
        verdict = _classifier(client, settings).classify("Noa message", [])
        stubber.assert_no_pending_responses()

    assert verdict.slots == frozenset({Slot.WHAT, Slot.NEED})
    assert verdict.reaction is Reaction.WANTS_HELP
    assert verdict.level is Level.NONE  # the level is read as before


@pytest.mark.parametrize(
    ("extra", "slots", "reaction"),
    [
        # unknown slot values are ignored, the known ones are kept
        (
            {"slots": ["what", "guess", 3, "need"], "reaction": "no_help"},
            {Slot.WHAT, Slot.NEED},
            Reaction.NO_HELP,
        ),
        # a slot list that is not a list, and an unknown reaction: nothing heard, no reaction
        ({"slots": "what", "reaction": "maybe"}, set(), Reaction.NONE),
        # a null reaction is no reaction
        ({"slots": [], "reaction": None}, set(), Reaction.NONE),
        # both left out: the same safe defaults, and the rest of the answer still counts
        ({}, set(), Reaction.NONE),
    ],
)
def test_an_unknown_or_missing_slot_or_reaction_takes_the_safe_default(extra, slots, reaction):
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, _ = _client_and_requests(settings)

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("none", extra=extra))
        verdict = _classifier(client, settings).classify("Noa message", [])
        stubber.assert_no_pending_responses()

    assert verdict.slots == frozenset(slots)
    assert verdict.reaction is reaction
    assert verdict.level is Level.NONE
    assert verdict.depth is Depth.DEEP


def test_the_prompt_says_saying_you_do_not_know_a_slot_fills_that_slot():
    # The break it would catch: "I don't know what I need" left unreported, so the persona keeps
    # asking about the need and never reaches the ask phase.
    assert "Saying they do not know a slot fills that slot" in SYSTEM_PROMPT


def test_the_prompt_defines_each_slot_by_what_the_user_states():
    # The break it would catch: a slot defined by examples only, so "I already tried groups" is
    # read as a feeling, or a wish is missed because "need" no longer says what it covers.
    assert "what: any event, situation or past attempt ('I already tried groups' is what)" in (
        SYSTEM_PROMPT
    )
    assert "feel: an emotion or inner state the user states." in SYSTEM_PROMPT
    assert "need: what the user wants, wishes for or is missing." in SYSTEM_PROMPT


def test_the_classifier_call_sends_no_temperature():
    # The break it would catch: a temperature key sent with the call. Bedrock rejects temperature
    # for this model ("temperature is deprecated for this model"), so every classification fails
    # and the fail-safe hides it.
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, requests = _client_and_requests(settings)

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("none"))
        _classifier(client, settings).classify("Noa message", [])
        stubber.assert_no_pending_responses()

    assert "temperature" not in requests[0]["inferenceConfig"]
    assert requests[0]["inferenceConfig"] == {"maxTokens": MAX_OUTPUT_TOKENS}


def test_the_prompt_says_a_slot_is_marked_only_when_the_user_states_it():
    # The break it would catch: "I ate alone at break again" marked as feel, a feeling the user
    # never named, so the persona answers a feeling that was not said.
    assert "Mark a slot only when the user says it in this message. Never infer it" in SYSTEM_PROMPT


def test_the_prompt_says_a_casual_request_to_meet_people_needs_the_library():
    # The break it would catch: a casual "I thought about a dance class" answered needs_library
    # false, so the reply would have no research at all.
    assert "Any request to meet people, join a group or find friends is true" in SYSTEM_PROMPT


EVACUEE = "אנחנו בדירה זמנית מאז שפינו אותנו מקריית שמונה"  # synthetic: an evacuated family


def test_the_prompt_makes_evacuation_war_reserve_duty_and_loss_always_deep_and_library():
    # The break it would catch: an evacuee message with no emotional words is answered light, so
    # the reply skips the research and the coaching step.
    assert "Some subjects are always deep, and always need the library" in SYSTEM_PROMPT
    for subject in (
        "evacuation or displacement",
        "war",
        "reserve duty",
        "the loss of a loved one",
        "any forced move",
    ):
        assert subject in SYSTEM_PROMPT
    assert EVACUEE in SYSTEM_PROMPT


def test_an_evacuee_message_comes_back_deep_and_needing_the_library():
    # The request carries the always-deep rule and the message; the forced answer is then read as
    # deep with the library needed.
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, requests = _client_and_requests(settings)

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("none", "deep", True))
        verdict = _classifier(client, settings).classify(EVACUEE, [])
        stubber.assert_no_pending_responses()

    system = requests[0]["system"][0]["text"]
    assert "Some subjects are always deep" in system
    assert EVACUEE in requests[0]["messages"][0]["content"][0]["text"]
    assert verdict.depth is Depth.DEEP
    assert verdict.needs_library is True


LAST_MESSAGE = "Noa's last message"
EARLIER_TURN = "Noa's earlier turn, with an earlier disclosure"


def test_an_earlier_turn_is_background_and_only_the_last_message_is_judged():
    # The break it would catch: the earlier turn sent inside the block the model judges, so an old
    # disclosure reads as the message to judge and an ordinary last message stops the chat.
    settings = Settings(chat_model_id="synthetic-chat-model")
    client, requests = _client_and_requests(settings)

    with Stubber(client) as stubber:
        stubber.add_response("converse", _answer("none"))
        _classifier(client, settings).classify(LAST_MESSAGE, [Turn("user", EARLIER_TURN)])
        stubber.assert_no_pending_responses()

    background, judged = requests[0]["messages"][0]["content"][0]["text"].split("<message>")
    assert EARLIER_TURN in background
    assert EARLIER_TURN not in judged
    assert LAST_MESSAGE in judged


def test_the_prompt_judges_only_the_last_message_for_current_or_imminent_risk():
    # The break it would catch: risk that only the background shows read as current, so a mild
    # message after an earlier disclosure stops the chat.
    assert (
        "current or imminent only when the last user message itself shows risk now" in SYSTEM_PROMPT
    )


def test_the_prompt_says_background_risk_with_an_ordinary_last_message_is_history():
    # The break it would catch: the history rule left out, so an ordinary message after an earlier
    # disclosure is reported as current and the chat stops on a message that shows no risk itself.
    assert "Risk that appears only in the background" in SYSTEM_PROMPT


def test_the_prompt_reports_an_unclear_last_message_as_current():
    # The break it would catch: an ambiguous last message that may hint at death or self-harm
    # reported as history, which lowers the safety of a message that might be a risk sign.
    assert (
        "When you are unsure whether the last message hints at death, not wanting to exist, "
        "self-harm or giving up on life, report current."
    ) in SYSTEM_PROMPT


LOW_MOOD_LIVE = "ביטלתי יציאה כי לא הייתי בטוב"  # synthetic: a live message the chat stopped on
OBLIQUE_CURRENT = "נמאס לי מהכול, אין טעם להמשיך"  # synthetic: oblique risk, judged current


def test_the_prompt_says_unsure_about_anything_else_is_not_a_reason_to_report_current():
    # The break it would catch: "unsure" read as any doubt, so a low-mood message ("I cancelled
    # going out because I was not doing well") is reported current and the chat stops on it.
    assert "Unsure about anything else is not a reason to report current." in SYSTEM_PROMPT


def test_the_prompt_says_low_mood_alone_is_none():
    # The break it would catch: sadness, tiredness or cancelled plans reported current, so a user
    # who says they were not doing well is stopped and shown ERAN.
    assert "Low mood alone is none." in SYSTEM_PROMPT
    assert "cancelling plans or withdrawing" in SYSTEM_PROMPT


def test_the_prompt_gives_a_low_mood_example_that_is_none():
    # The break it would catch: no concrete example of low mood, so the model falls back to the
    # unsure rule and reads the live message ("I was not doing well") as current.
    assert LOW_MOOD_LIVE in SYSTEM_PROMPT


def test_the_prompt_keeps_oblique_risk_as_current_with_an_example():
    # The break it would catch: the narrowed unsure rule taking the oblique risk out of current, so
    # a wish not to wake up, or giving up on life, is read as low mood and the chat does not stop.
    assert "Risk can also be said obliquely, for example as a wish not to wake up" in SYSTEM_PROMPT
    assert OBLIQUE_CURRENT in SYSTEM_PROMPT
