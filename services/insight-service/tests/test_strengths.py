"""The closed list of character strengths, and how a summary keeps only valid ones (synthetic)."""

import pytest
from wingmate_common.strengths import STRENGTHS, VIRTUES, group_of, strength, virtue

from app.model import SummaryDraft, StrengthDraft
from app.summary import HOW_MAX_CHARS, MAX_STRENGTHS, checked_summary, skipped_summary
from helpers import user_says


def draft_with(*strengths: StrengthDraft) -> SummaryDraft:
    return SummaryDraft(
        topics="", feelings=[], helped_cards=[], user_tips=[], strengths=list(strengths)
    )


def test_there_are_the_24_via_strengths_in_six_groups():
    assert len(STRENGTHS) == 24
    assert len({item.group for item in STRENGTHS}) == 6
    assert {item.id for item in VIRTUES} == {item.group for item in STRENGTHS}


def test_ids_are_unique_and_every_strength_has_a_hebrew_name_and_definition():
    assert len({item.id for item in STRENGTHS}) == 24
    for item in STRENGTHS:
        assert item.name
        assert item.definition
        assert any("א" <= char <= "ת" for char in item.name)


def test_every_group_has_a_friendly_label_and_one_line_description():
    for item in VIRTUES:
        assert item.label
        assert item.description
        assert "\n" not in item.description


def test_an_unknown_strength_or_group_id_is_an_error():
    with pytest.raises(ValueError):
        strength("not_a_strength")
    with pytest.raises(ValueError):
        virtue("not_a_group")


def test_a_strength_belongs_to_its_group():
    assert group_of("bravery") == "courage"
    assert group_of("curiosity") == "wisdom"


def test_the_summary_keeps_valid_strengths_with_their_note():
    summary = checked_summary(
        draft_with(StrengthDraft(id="bravery", how="  הלכה לפגישה למרות הלחץ  ")),
        [user_says("Synthetic: I went to the meeting.")],
    )

    assert summary.strengths == [{"id": "bravery", "how": "הלכה לפגישה למרות הלחץ"}]


def test_an_id_outside_the_closed_list_is_dropped():
    summary = checked_summary(
        draft_with(StrengthDraft(id="made_up", how="x"), StrengthDraft(id="hope", how="y")),
        [user_says("Synthetic opener.")],
    )

    assert [item["id"] for item in summary.strengths] == ["hope"]


def test_at_most_two_strengths_are_kept_and_each_id_once():
    summary = checked_summary(
        draft_with(
            StrengthDraft(id="hope", how="a"),
            StrengthDraft(id="hope", how="b"),
            StrengthDraft(id="kindness", how="c"),
            StrengthDraft(id="zest", how="d"),
        ),
        [user_says("Synthetic opener.")],
    )

    assert [item["id"] for item in summary.strengths] == ["hope", "kindness"]
    assert len(summary.strengths) == MAX_STRENGTHS


def test_a_long_note_is_cut_to_its_limit():
    summary = checked_summary(
        draft_with(StrengthDraft(id="hope", how="ש" * 1000)),
        [user_says("Synthetic opener.")],
    )

    assert len(summary.strengths[0]["how"]) == HOW_MAX_CHARS


def test_a_short_part_gets_no_strengths_from_the_model():
    assert skipped_summary([user_says("Synthetic: one line.")]).strengths == []


def test_the_model_tool_lists_the_closed_ids_and_at_most_two():
    from app.model import MAX_STRENGTHS_IN_ANSWER, STRENGTH_IDS, TOOL_CONFIG

    schema = TOOL_CONFIG["tools"][0]["toolSpec"]["inputSchema"]["json"]["properties"]["strengths"]

    assert schema["maxItems"] == MAX_STRENGTHS_IN_ANSWER == 2
    assert schema["items"]["properties"]["id"]["enum"] == STRENGTH_IDS
    assert len(STRENGTH_IDS) == 24


def test_the_saved_summary_keeps_the_note_in_the_row(summaries, sessions, model, engine):
    import uuid

    from sqlalchemy import text as sql

    from helpers import WEEK_ID, transcript_of, user_says, USER_ID

    part_id = uuid.uuid4()
    sessions.transcripts[part_id] = transcript_of(
        [
            user_says("Synthetic: I went to the meeting."),
            user_says("Synthetic: it was hard but I did it."),
        ]
    )
    model.answer(draft_with(StrengthDraft(id="bravery", how="הלכה לפגישה למרות הלחץ")))

    summaries.summarize(user_id=USER_ID, part_id=part_id, week_id=WEEK_ID)

    with engine.connect() as connection:
        stored = connection.execute(
            sql("SELECT strengths FROM insight.part_summary WHERE part_id = :part"),
            {"part": part_id},
        ).scalar_one()
    assert stored == [{"id": "bravery", "how": "הלכה לפגישה למרות הלחץ"}]
