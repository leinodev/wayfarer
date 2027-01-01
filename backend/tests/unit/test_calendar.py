"""The calendar read model: where each goal sits in time, what was logged, how habits did."""

import uuid
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

from app.models import Cadence, GoalKind, GoalStatus
from app.services.calendar import (
    CalendarGoalData,
    Span,
    build_calendar,
    goal_span,
    habit_periods_in_range,
    overlaps,
)

TODAY = date(2026, 11, 7)  # a Saturday
GROUP = uuid.uuid4()


def goal(**kw: Any) -> CalendarGoalData:
    base = CalendarGoalData(
        id=uuid.uuid4(),
        title="ML course",
        group_id=GROUP,
        parent_goal_id=None,
        kind=GoalKind.TARGET,
        status=GoalStatus.ACTIVE,
        priority=3,
        tags=[],
        start_date=date(2026, 10, 1),
        deadline=date(2026, 12, 15),
        completed_on=None,
        progress=0.5,
        expected_progress=0.5,
        pace_gap=0.0,
        progress_label="15 / 30",
        unit=None,
        cadence=None,
        cadence_target=None,
        min_daily_value=None,
    )
    return replace(base, **kw)


def habit(cadence: Cadence = Cadence.WEEKLY, target: int = 3, **kw: Any) -> CalendarGoalData:
    return goal(
        kind=GoalKind.HABIT, cadence=cadence, cadence_target=Decimal(target), deadline=None, **kw
    )


# --- spans -------------------------------------------------------------------------------


def test_a_goal_with_a_deadline_spans_start_to_deadline() -> None:
    assert goal_span(goal(), TODAY) == Span(date(2026, 10, 1), date(2026, 12, 15), False, 0)


def test_an_active_goal_past_its_deadline_has_an_overdue_tail() -> None:
    span = goal_span(goal(deadline=date(2026, 11, 3)), TODAY)
    assert span == Span(date(2026, 10, 1), date(2026, 11, 3), False, 4)


def test_only_active_goals_are_overdue() -> None:
    paused = goal(deadline=date(2026, 11, 3), status=GoalStatus.PAUSED)
    assert goal_span(paused, TODAY).overdue_days == 0


def test_a_completed_goal_without_a_deadline_ends_on_completion() -> None:
    done = goal(deadline=None, status=GoalStatus.COMPLETED, completed_on=date(2026, 11, 3))
    assert goal_span(done, TODAY) == Span(date(2026, 10, 1), date(2026, 11, 3), False, 0)


def test_an_open_goal_without_a_deadline_runs_to_today() -> None:
    assert goal_span(goal(deadline=None), TODAY) == Span(date(2026, 10, 1), TODAY, True, 0)


def test_an_open_goal_starting_in_the_future_is_a_single_day() -> None:
    later = goal(deadline=None, start_date=date(2026, 11, 20))
    assert goal_span(later, TODAY) == Span(date(2026, 11, 20), date(2026, 11, 20), True, 0)


def test_a_cancelled_goal_without_a_deadline_is_a_single_day() -> None:
    dropped = goal(deadline=None, status=GoalStatus.CANCELLED)
    assert goal_span(dropped, TODAY) == Span(date(2026, 10, 1), date(2026, 10, 1), False, 0)


# --- overlap -----------------------------------------------------------------------------


def test_overlap_counts_the_overdue_tail() -> None:
    late = goal(deadline=date(2026, 10, 20))
    span = goal_span(late, TODAY)
    assert overlaps(late, span, date(2026, 11, 1), date(2026, 11, 30))
    assert not overlaps(late, span, date(2026, 12, 1), date(2026, 12, 31))


def test_a_late_completion_shows_in_the_month_it_happened() -> None:
    done = goal(
        deadline=date(2026, 10, 10), status=GoalStatus.COMPLETED, completed_on=date(2026, 11, 2)
    )
    assert overlaps(done, goal_span(done, TODAY), date(2026, 11, 1), date(2026, 11, 30))


def test_no_overlap_before_a_goal_starts() -> None:
    g = goal()
    assert not overlaps(g, goal_span(g, TODAY), date(2026, 9, 1), date(2026, 9, 30))


# --- habit periods -----------------------------------------------------------------------


def test_weekly_periods_count_the_whole_week_even_across_the_range_edge() -> None:
    h = habit()
    # The range starts on Wednesday Nov 4; Monday and Tuesday still count for that week.
    entries = [(date(2026, 11, 2), Decimal(1)), (date(2026, 11, 3), Decimal(1))]
    periods = habit_periods_in_range(h, entries, date(2026, 11, 4), date(2026, 11, 7), TODAY)
    assert [(p.start, p.end, p.done, p.target, p.met) for p in periods] == [
        (date(2026, 11, 2), date(2026, 11, 8), 2, 3, False)
    ]


def test_periods_stop_at_the_current_one() -> None:
    h = habit(cadence=Cadence.DAILY, target=1)
    periods = habit_periods_in_range(h, [], date(2026, 11, 5), date(2026, 11, 30), TODAY)
    assert [p.start for p in periods] == [date(2026, 11, 5), date(2026, 11, 6), TODAY]


def test_periods_start_with_the_one_containing_the_start_date() -> None:
    h = habit(start_date=date(2026, 10, 29))  # a Thursday
    periods = habit_periods_in_range(h, [], date(2026, 10, 1), date(2026, 11, 7), TODAY)
    assert [p.start for p in periods] == [date(2026, 10, 26), date(2026, 11, 2)]


def test_a_period_is_met_once_done_reaches_the_target() -> None:
    h = habit(target=2)
    entries = [(date(2026, 11, 2), Decimal(1)), (date(2026, 11, 4), Decimal(1))]
    [period] = habit_periods_in_range(h, entries, date(2026, 11, 2), date(2026, 11, 8), TODAY)
    assert period.met


def test_min_daily_value_decides_what_counts() -> None:
    h = habit(target=1, min_daily_value=Decimal(30))
    entries = [(date(2026, 11, 2), Decimal(10))]
    [period] = habit_periods_in_range(h, entries, date(2026, 11, 2), date(2026, 11, 8), TODAY)
    assert period.done == 0


# --- whole calendar ----------------------------------------------------------------------


def test_build_calendar_keeps_overlapping_goals_with_activity_and_habits() -> None:
    course = goal(title="Course", start_date=date(2026, 11, 3))
    gym = habit(title="Gym", start_date=date(2026, 10, 1))
    old = goal(
        title="Old",
        start_date=date(2026, 1, 1),
        deadline=date(2026, 2, 1),
        status=GoalStatus.COMPLETED,
        completed_on=date(2026, 2, 1),
    )
    entries = {
        course.id: [(date(2026, 10, 30), Decimal(2)), (date(2026, 11, 4), Decimal(3))],
        gym.id: [(date(2026, 11, 2), Decimal(1))],
    }
    start, end = date(2026, 11, 2), date(2026, 11, 8)
    cal = build_calendar([old, course, gym], entries, [date(2026, 11, 3)], start, end, TODAY)

    assert (cal.range_from, cal.range_to, cal.today) == (start, end, TODAY)
    assert [g.title for g in cal.goals] == ["Gym", "Course"]  # by span start
    gym_out = cal.goals[0]
    assert (gym_out.span_start, gym_out.span_end, gym_out.open_ended) == (
        date(2026, 10, 1),
        TODAY,
        True,
    )
    assert [(a.date, a.goal_id, a.value) for a in cal.activity] == [
        (date(2026, 11, 2), gym.id, 1.0),
        (date(2026, 11, 4), course.id, 3.0),
    ]
    assert [(p.goal_id, p.done) for p in cal.habit_periods] == [(gym.id, 1)]
    assert cal.checkin_dates == [date(2026, 11, 3)]


def test_build_calendar_breaks_start_ties_by_priority_then_title() -> None:
    b = goal(title="b", priority=2)
    a = goal(title="A", priority=2)
    urgent = goal(title="z", priority=1)
    cal = build_calendar([b, a, urgent], {}, [], date(2026, 11, 1), date(2026, 11, 30), TODAY)
    assert [g.title for g in cal.goals] == ["z", "A", "b"]
