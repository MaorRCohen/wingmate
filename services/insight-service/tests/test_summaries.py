"""Summarizing a paused part: what is saved, what reaches the model, memory and the tracer.

The database is real (TEST_DATABASE_URL). Session-service, Bedrock and Langfuse are fakes.
Synthetic data only (persona "Noa").
"""

import uuid

import pytest
from app.db import PartSummary
from app.model import SummaryDraft, SummaryModelError, TipDraft
from app.session_client import FactIn, SessionUnavailable
from app.summaries import Outcome, SummaryFailed, SummaryService
from fakes import FakeSessionClient, FakeSummaryModel, FakeTracer
from helpers import USER_ID, WEEK_ID, app_replies, new_part_id, transcript_of, user_says
from sqlalchemy import select
from sqlalchemy.orm import Session

CARD_THREE = (3, "Synthetic card three")
CARD_FOUR = (4, "Synthetic card four")


def summarize(summaries: SummaryService, part_id: uuid.UUID) -> Outcome:
    return summaries.summarize(user_id=USER_ID, part_id=part_id, week_id=WEEK_ID)


def rows_for(db: Session, part_id: uuid.UUID) -> list[PartSummary]:
    return list(db.scalars(select(PartSummary).where(PartSummary.part_id == part_id)))


def a_part_with_two_messages(sessions: FakeSessionClient, part_id: uuid.UUID) -> None:
    sessions.transcripts[part_id] = transcript_of(
        [
            user_says("Synthetic first message."),
            app_replies("Synthetic reply.", cards=(CARD_THREE, CARD_FOUR)),
            user_says("Synthetic: that did not help.", reaction="no_help"),
            app_replies("Synthetic second reply."),
        ]
    )


def test_a_short_part_is_saved_without_a_model_call(
    summaries: SummaryService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    part_id = new_part_id()
    sessions.transcripts[part_id] = transcript_of([user_says("Synthetic only message.")])

    outcome = summarize(summaries, part_id)

    assert outcome is Outcome.SKIPPED
    (row,) = rows_for(db, part_id)
    assert row.skipped_llm is True
    assert row.topics == ""
    assert row.feelings == []
    assert model.prompts == []


def test_not_helped_cards_come_from_the_no_help_messages_without_the_model(
    summaries: SummaryService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    part_id = new_part_id()
    a_part_with_two_messages(sessions, part_id)
    model.answer(SummaryDraft(topics="", feelings=[], helped_cards=[], user_tips=[]))

    summarize(summaries, part_id)

    (row,) = rows_for(db, part_id)
    assert row.not_helped_cards == [3, 4]
    assert row.skipped_llm is False
    assert len(model.prompts) == 1


def test_uncited_helped_cards_and_unknown_feelings_are_dropped(
    summaries: SummaryService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    part_id = new_part_id()
    a_part_with_two_messages(sessions, part_id)
    model.answer(
        SummaryDraft(
            topics="Synthetic topic.",
            feelings=["joy", "made-up-feeling"],
            helped_cards=[3, 99],  # 99 was never cited in this part
            user_tips=[],
        )
    )

    summarize(summaries, part_id)

    (row,) = rows_for(db, part_id)
    assert row.helped_cards == [3]
    assert row.feelings == ["joy"]
    assert row.topics == "Synthetic topic."


def test_a_second_summary_of_the_same_part_saves_nothing(
    summaries: SummaryService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    part_id = new_part_id()
    a_part_with_two_messages(sessions, part_id)
    model.answer(
        SummaryDraft(
            topics="",
            feelings=[],
            helped_cards=[],
            user_tips=[TipDraft(text="Synthetic tip", message_index=0)],
        )
    )

    first = summarize(summaries, part_id)
    writes_after_first = len(sessions.memory_writes)
    second = summarize(summaries, part_id)

    assert first is Outcome.SAVED
    assert second is Outcome.ALREADY
    assert len(rows_for(db, part_id)) == 1
    assert len(model.prompts) == 1  # the second call did not reach the model
    assert len(sessions.memory_writes) == writes_after_first  # nor memory


def test_a_bedrock_failure_saves_no_row_and_a_later_attempt_can_save_it(
    summaries: SummaryService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    part_id = new_part_id()
    a_part_with_two_messages(sessions, part_id)
    model.fail(SummaryModelError("synthetic model failure"))

    with pytest.raises(SummaryFailed):
        summarize(summaries, part_id)

    assert rows_for(db, part_id) == []
    model.answer(
        SummaryDraft(topics="Synthetic topic.", feelings=[], helped_cards=[], user_tips=[])
    )
    assert summarize(summaries, part_id) is Outcome.SAVED
    assert len(rows_for(db, part_id)) == 1


def test_a_session_failure_saves_no_row(
    summaries: SummaryService, sessions: FakeSessionClient, db: Session
):
    part_id = new_part_id()  # no transcript: the session fake reports it unavailable

    with pytest.raises(SummaryFailed):
        summarize(summaries, part_id)

    assert rows_for(db, part_id) == []


def test_a_transcript_of_another_user_is_refused_before_the_model(
    summaries: SummaryService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    part_id = new_part_id()
    other_user = uuid.uuid4()
    sessions.transcripts[part_id] = transcript_of(
        [user_says("Synthetic one."), user_says("Synthetic two.")], user_id=other_user
    )

    with pytest.raises(SummaryFailed):
        summarize(summaries, part_id)

    assert rows_for(db, part_id) == []
    assert model.prompts == []


def test_a_memory_failure_keeps_the_summary(
    summaries: SummaryService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    db: Session,
):
    part_id = new_part_id()
    a_part_with_two_messages(sessions, part_id)
    model.answer(SummaryDraft(topics="", feelings=[], helped_cards=[], user_tips=[]))
    sessions.memory_error = SessionUnavailable("synthetic memory outage")

    outcome = summarize(summaries, part_id)

    assert outcome is Outcome.SAVED
    assert len(rows_for(db, part_id)) == 1


def test_each_card_and_each_tip_becomes_one_memory_fact(
    summaries: SummaryService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
):
    part_id = new_part_id()
    sessions.transcripts[part_id] = transcript_of(
        [
            user_says("Synthetic first message."),
            app_replies("Synthetic reply.", cards=(CARD_THREE,)),
            user_says("Synthetic: that did not help.", reaction="no_help"),
            app_replies("Synthetic reply.", cards=(CARD_FOUR,)),
            user_says("Synthetic: that helped.", reaction="none"),
        ]
    )
    model.answer(
        SummaryDraft(
            topics="",
            feelings=[],
            helped_cards=[4],
            user_tips=[TipDraft(text="Synthetic tip: a walk with a friend", message_index=4)],
        )
    )

    summarize(summaries, part_id)

    assert sessions.memory_writes == [
        FactIn(
            kind="preference",
            text="לא עזר לה: Synthetic card three",
            source_part_id=part_id,
            source="conversation",
        ),
        FactIn(
            kind="preference",
            text="עזר לה: Synthetic card four",
            source_part_id=part_id,
            source="conversation",
        ),
        FactIn(
            kind="fact",
            text="Synthetic tip: a walk with a friend",
            source_part_id=part_id,
            source="user",
        ),
    ]


def test_the_tracer_gets_counts_and_tokens_for_the_summary(
    summaries: SummaryService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    tracer: FakeTracer,
):
    part_id = new_part_id()
    a_part_with_two_messages(sessions, part_id)
    model.answer(
        SummaryDraft(
            topics="",
            feelings=["sadness", "hope"],
            helped_cards=[3],
            user_tips=[TipDraft(text="Synthetic tip", message_index=0)],
        )
    )

    summarize(summaries, part_id)

    (call,) = tracer.calls
    assert call["feelings"] == 2
    assert call["helped"] == 1
    assert call["not_helped"] == 2
    assert call["tips"] == 1
    assert call["skipped_llm"] is False
    assert call["input_tokens"] == 120
    assert call["output_tokens"] == 40
    assert isinstance(call["latency_ms"], int)


def test_no_text_of_the_part_reaches_the_tracer(
    summaries: SummaryService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
    tracer: FakeTracer,
):
    part_id = new_part_id()
    a_part_with_two_messages(sessions, part_id)
    model.answer(
        SummaryDraft(
            topics="Synthetic topic words",
            feelings=["sadness"],
            helped_cards=[3],
            user_tips=[TipDraft(text="Synthetic tip words", message_index=0)],
        )
    )

    summarize(summaries, part_id)

    for call in tracer.calls:
        for value in call.values():
            assert isinstance(value, int | bool | type(None))
    assert "Synthetic" not in repr(tracer.calls)


def test_a_tip_taken_from_an_agent_reply_is_not_saved_as_the_users_own(
    summaries: SummaryService,
    sessions: FakeSessionClient,
    model: FakeSummaryModel,
):
    part_id = new_part_id()
    a_part_with_two_messages(sessions, part_id)  # index 1 is the agent's first reply
    model.answer(
        SummaryDraft(
            topics="",
            feelings=[],
            helped_cards=[],
            user_tips=[TipDraft(text="Synthetic: try a walk with a friend", message_index=1)],
        )
    )

    summarize(summaries, part_id)

    assert [fact for fact in sessions.memory_writes if fact.source == "user"] == []
