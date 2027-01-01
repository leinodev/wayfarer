import math
from datetime import date, timedelta

import pandas as pd

from tests.unit.frames import TODAY, days_back, habit, make_frame, milestone, target


def test_window_and_index() -> None:
    frame = make_frame(days=30)
    assert frame.start == TODAY - timedelta(days=29)
    assert len(frame.dates) == 30
    assert frame.dates[-1] == pd.Timestamp(TODAY)


def test_values_are_zero_inside_and_nan_outside_the_active_span() -> None:
    late = TODAY - timedelta(days=5)
    goal = target("Apply", {late: 2}, target_value=10, start=late)
    frame = make_frame([goal], days=30)
    column = frame.values[goal.meta.id]
    assert math.isnan(column[pd.Timestamp(late - timedelta(days=1))])
    assert column[pd.Timestamp(late)] == 2
    assert column[pd.Timestamp(TODAY)] == 0


def test_done_respects_minimum_daily_value() -> None:
    workout = habit("Workout", [], min_daily=20, start=TODAY - timedelta(days=10))
    workout.entries = {TODAY - timedelta(days=1): 30, TODAY - timedelta(days=2): 10}
    frame = make_frame([workout], days=14)
    done = frame.done[workout.meta.id]
    assert done[pd.Timestamp(TODAY - timedelta(days=1))] == 1
    assert done[pd.Timestamp(TODAY - timedelta(days=2))] == 0
    assert math.isnan(done[pd.Timestamp(TODAY - timedelta(days=13))])  # before start


def test_activity_counts_entries_and_step_completions() -> None:
    visa = milestone(
        "Visa", steps_total=4, step_dates=[TODAY - timedelta(days=3)], start=date(2026, 9, 1)
    )
    frame = make_frame([visa], days=14)
    activity = frame.activity[visa.meta.id]
    assert activity[pd.Timestamp(TODAY - timedelta(days=3))] == 1
    assert activity[pd.Timestamp(TODAY - timedelta(days=2))] == 0


def test_output_is_normalized_progress_per_day() -> None:
    day = TODAY - timedelta(days=1)
    apps = target("Apply", {day: 2}, target_value=10, start=date(2026, 9, 1))
    visa = milestone("Visa", steps_total=4, step_dates=[day], start=date(2026, 9, 1))
    frame = make_frame([apps, visa], days=14)
    assert frame.output[pd.Timestamp(day)] == 0.2 + 0.25
    assert frame.output[pd.Timestamp(TODAY)] == 0


def test_checkins_keep_missing_days_missing() -> None:
    frame = make_frame(checkins={TODAY: {"mood": 4, "sleep_hours": 7.5}}, days=7)
    assert frame.checkins.loc[pd.Timestamp(TODAY), "mood"] == 4
    assert math.isnan(frame.checkins.loc[pd.Timestamp(TODAY - timedelta(days=1)), "mood"])
    assert list(frame.checkins.columns) == [
        "mood",
        "energy",
        "stress",
        "productivity",
        "sleep_hours",
    ]


def test_history_before_the_window_is_kept_for_forecasts() -> None:
    old = TODAY - timedelta(days=200)
    goal = target("Apply", {old: 5}, target_value=10, start=old)
    frame = make_frame([goal], days=30)
    assert frame.entries[goal.meta.id][0][0] == old


def test_habit_listing() -> None:
    frame = make_frame([habit("A", days_back(3)), target("B", {}, target_value=1, start=TODAY)])
    assert [g.title for g in frame.habits()] == ["A"]
