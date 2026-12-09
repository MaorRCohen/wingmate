"""The progress report's numbers and choices, computed in code. Synthetic data (persona Noa)."""

from app.progress_report import (
    MAX_GROWTH,
    MAX_GROUPS,
    TaskFacts,
    build_report,
    window_weeks,
)
from progress_builders import NO_TITLES, WEEKS, four_weeks, talk


def test_fewer_than_four_talk_weeks_gives_no_report():
    talks = [talk(0), talk(1), talk(2)]

    assert build_report(talks, [], NO_TITLES) is None


def test_the_window_is_the_last_four_talk_weeks_in_time_order():
    talks = [talk(index) for index in range(6)]

    assert window_weeks(talks) == WEEKS[2:6]


def test_the_numbers_count_talks_and_the_window_tasks():
    tasks = [
        TaskFacts(WEEKS[0], "to call an old friend", "done"),
        TaskFacts(WEEKS[1], "to join a class", "open"),
        TaskFacts(WEEKS[2], "to walk alone", "done"),
        TaskFacts(WEEKS[7], "a task from before the window", "skipped"),
    ]

    report = build_report(four_weeks(), tasks, NO_TITLES)

    assert (report.weeks, report.talks) == (4, 4)
    assert (report.tasks_done, report.tasks_total) == (2, 3)


def test_the_shares_are_over_talks_in_each_half_of_the_window():
    report = build_report(four_weeks(), [], NO_TITLES)

    # Hard feelings: talks 0 and 1 (first half, both), talk 2 has none; talk 3 none. The first half
    # is weeks 0 and 1; the last half is weeks 2 and 3.
    assert report.hard.first == 1.0
    assert report.hard.last == 0.0
    assert report.good.first == 0.0
    assert report.good.last == 1.0


def test_a_group_shows_only_when_a_talk_showed_it_and_at_most_four_groups():
    report = build_report(four_weeks(), [], NO_TITLES)

    labels = [line.id for line in report.groups]
    assert labels == ["courage", "transcendence"]
    assert len(labels) <= MAX_GROUPS


def test_the_group_bands_are_shares_of_the_talks():
    report = build_report(four_weeks(), [], NO_TITLES)
    courage = next(line for line in report.groups if line.id == "courage")

    assert courage.band.first == 1.0  # talks 0 and 1 showed bravery
    assert courage.band.last == 0.5  # talk 2 did, talk 3 did not


def test_the_last_talk_names_its_feelings_and_its_week_task_with_the_result():
    talks = four_weeks()
    tasks = [TaskFacts(WEEKS[3], "to call a friend from the army", "done")]

    report = build_report(talks, tasks, NO_TITLES)

    assert report.last_talk.feelings == "הקלה ותקווה"
    assert report.last_talk.task_text == "to call a friend from the army"
    assert report.last_talk.task_result == "עמדת בה"


def test_a_last_talk_with_no_task_has_no_task_text():
    report = build_report(four_weeks(), [], NO_TITLES)

    assert report.last_talk.task_text is None
    assert report.last_talk.task_result is None


def test_helped_cards_are_titled_top_first_and_only_when_the_title_is_known():
    talks = four_weeks(talk(3, helped=[7, 9]))
    titles = {7: "Synthetic card seven", 9: "Synthetic card nine"}

    report = build_report(talks, [], titles)

    assert report.helped_titles == ("Synthetic card seven", "Synthetic card nine")


def test_a_card_with_no_known_title_is_left_out():
    report = build_report(four_weeks(), [], {})

    assert report.helped_titles == ()


def test_the_tip_is_the_latest_talks_first_tip():
    report = build_report(four_weeks(), [], NO_TITLES)

    assert report.tip == "walks at night"


def test_a_recurring_hard_feeling_is_a_growth_point_with_the_evening_when_mostly_evening():
    talks = [
        talk(0, feelings=["loneliness"], hour=20),
        talk(1, feelings=["loneliness"], hour=21),
        talk(2, feelings=["loneliness"], hour=10),
        talk(3, feelings=["relief"]),
    ]

    report = build_report(talks, [], NO_TITLES)
    feeling_point = report.growth[0]

    assert feeling_point.kind == "feeling"
    assert feeling_point.slots == {"growth_feeling": "בדידות", "when": "בערב"}


def test_a_feeling_in_one_talk_only_is_not_a_growth_point():
    talks = [talk(0, feelings=["sadness"]), talk(1), talk(2), talk(3)]

    report = build_report(talks, [], NO_TITLES)

    assert all(point.kind != "feeling" for point in report.growth)


def test_a_recurring_feeling_during_the_day_has_no_when():
    talks = [
        talk(0, feelings=["anger"], hour=11),
        talk(1, feelings=["anger"], hour=12),
        talk(2),
        talk(3),
    ]

    report = build_report(talks, [], NO_TITLES)

    assert report.growth[0].slots == {"growth_feeling": "כעס"}


def test_the_latest_open_task_is_a_growth_point():
    tasks = [TaskFacts(WEEKS[1], "to join a class", "open"), TaskFacts(WEEKS[2], "to walk", "done")]

    report = build_report(four_weeks(), tasks, NO_TITLES)

    assert {"kind": "task", "slots": {"open_task": "to join a class"}} in [
        {"kind": point.kind, "slots": point.slots} for point in report.growth
    ]


def test_the_strength_that_changed_least_is_a_growth_point():
    report = build_report(four_weeks(), [], NO_TITLES)
    strength_point = next(point for point in report.growth if point.kind == "strength")

    # Courage went from 100% to 50% (a change of 50 points). Transcendence (hope) went from 0% to
    # 100% in talks 2 and 3, a larger change, so courage is the least changed only if it is smaller.
    shown = {line.label: abs(line.band.last - line.band.first) for line in report.groups}
    least = min(shown, key=shown.get)
    assert strength_point.slots == {"growth_group": least}


def test_growth_points_are_at_most_three():
    tasks = [TaskFacts(WEEKS[3], "to join a class", "open")]
    talks = [
        talk(0, feelings=["loneliness"], strengths=["bravery"], hour=20),
        talk(1, feelings=["loneliness"], strengths=["hope"], hour=20),
        talk(2, feelings=["loneliness"], strengths=["zest"], hour=20),
        talk(3, feelings=["loneliness"], strengths=["love"], hour=20),
    ]

    report = build_report(talks, tasks, NO_TITLES)

    assert len(report.growth) == MAX_GROWTH == 3


def test_no_talks_with_strengths_gives_no_groups_and_no_strength_point():
    talks = [talk(index) for index in range(4)]

    report = build_report(talks, [], NO_TITLES)

    assert report.groups == ()
    assert all(point.kind != "strength" for point in report.growth)
