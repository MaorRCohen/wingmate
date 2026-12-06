"""The listen-first state of a part: what has been heard, how many messages, and whether the user
asked for help. Pure functions, no database, no Bedrock. Synthetic data only.
"""

from app.listening import Listening, Phase, Reaction, Slot, missing, next_listening, phase

WHAT, FEEL, NEED = Slot.WHAT, Slot.FEEL, Slot.NEED
NONE, WANTS_HELP, NO_HELP = Reaction.NONE, Reaction.WANTS_HELP, Reaction.NO_HELP


def run(steps: list[tuple[tuple[Slot, ...], Reaction]]) -> list[Listening]:
    """The state after each message of a part, given what each message reported."""
    states: list[Listening] = []
    previous: Listening | None = None
    for reported, reaction in steps:
        previous = next_listening(previous, reported, reaction)
        states.append(previous)
    return states


def test_the_first_message_starts_empty_and_counts_one():
    state = next_listening(None, [], NONE)

    assert state == Listening(slots=frozenset(), messages=1, solving=False)
    assert phase(state) is Phase.LISTEN


def test_slots_accumulate_across_messages():
    states = run([((WHAT,), NONE), ((NEED,), NONE)])

    assert states[-1] == Listening(slots=frozenset({WHAT, NEED}), messages=2, solving=False)
    assert missing(states[-1]) == [FEEL]


def test_all_slots_after_one_message_only_listen():
    state = next_listening(None, (WHAT, FEEL, NEED), NONE)

    assert phase(state) is Phase.LISTEN


def test_all_slots_after_two_messages_are_ready_to_ask():
    states = run([((WHAT, FEEL, NEED), NONE), ((), NONE)])

    assert [phase(s) for s in states] == [Phase.LISTEN, Phase.ASK]


def test_a_slot_still_missing_after_four_messages_focuses_on_it():
    states = run([((WHAT,), NONE), ((), NONE), ((), NONE), ((), NONE)])

    assert phase(states[2]) is Phase.LISTEN
    assert phase(states[3]) is Phase.FOCUS
    assert missing(states[3]) == [FEEL, NEED]


def test_all_slots_after_four_messages_ask_rather_than_focus():
    states = run([((WHAT, FEEL, NEED), NONE), ((), NONE), ((), NONE), ((), NONE)])

    assert phase(states[3]) is Phase.ASK


def test_wants_help_at_the_first_message_solves_and_stays_solve():
    states = run([((), WANTS_HELP), ((), NONE), ((WHAT,), NO_HELP)])

    assert [phase(s) for s in states] == [Phase.SOLVE, Phase.SOLVE, Phase.SOLVE]
    assert all(s.solving for s in states)


def test_asking_for_help_wins_over_asking_questions():
    states = run([((WHAT, FEEL, NEED), NONE), ((), WANTS_HELP)])

    assert phase(states[1]) is Phase.SOLVE


def test_no_help_does_not_change_the_phase():
    states = run([((WHAT, FEEL, NEED), NO_HELP), ((), NO_HELP)])

    assert [phase(s) for s in states] == [Phase.LISTEN, Phase.ASK]
    assert not any(s.solving for s in states)


def test_an_empty_report_with_none_keeps_the_earlier_slots():
    states = run([((WHAT, NEED), NONE), ((), NONE)])

    assert states[-1] == Listening(slots=frozenset({WHAT, NEED}), messages=2, solving=False)


def test_slots_reported_after_all_are_filled_change_nothing():
    full = next_listening(None, (WHAT, FEEL, NEED), NONE)
    after = next_listening(full, (WHAT,), NONE)

    assert after == Listening(slots=frozenset({WHAT, FEEL, NEED}), messages=2, solving=False)
    assert missing(after) == []
