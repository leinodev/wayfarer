from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from app.models import Cadence, GoalKind, GoalStatus
from app.services.progress import (
    GoalSnapshot,
    compute_progress,
    entry_counts,
    expected_progress,
    pace_gap,
    summarize,
)

TODAY = date(2026, 10, 14)  # Wednesday

TARGET = GoalSnapshot(
    kind=GoalKind.TARGET,
    status=GoalStatus.ACTIVE,
    target_value=Decimal(30),
    unit="applications",
    start_date=date(2026, 10, 1),
    deadline=date(2026, 10, 31),
)
MILESTONE = GoalSnapshot(
    kind=GoalKind.MILESTONE,
    status=GoalStatus.ACTIVE,
    start_date=date(2026, 10, 1),
    deadline=date(2026, 10, 31),
    steps_total=5,
    steps_done=2,
)
WEEKLY_HABIT = GoalSnapshot(
    kind=GoalKind.HABIT,
    status=GoalStatus.ACTIVE,
    cadence=Cadence.WEEKLY,
    cadence_target=Decimal(4),
    unit="sessions",
    start_date=date(2026, 9, 1),
)
DAILY_HABIT = replace(WEEKLY_HABIT, cadence=Cadence.DAILY, cadence_target=Decimal(1))


def entries(*pairs: tuple[int, float]) -> list[tuple[date, Decimal]]:
    """(day-of-October, value) pairs."""
    return [(date(2026, 10, d), Decimal(str(v))) for d, v in pairs]


class TestComputeProgress:
    def test_target_is_sum_over_target(self) -> None:
        assert compute_progress(TARGET, entries((2, 5), (3, 7)), TODAY) == pytest.approx(0.4)

    def test_target_is_clamped_to_one(self) -> None:
        assert compute_progress(TARGET, entries((2, 35)), TODAY) == 1.0

    def test_milestone_uses_checklist(self) -> None:
        assert compute_progress(MILESTONE, [], TODAY) == pytest.approx(0.4)

    def test_milestone_without_checklist_uses_manual_percent(self) -> None:
        manual = replace(MILESTONE, steps_total=0, steps_done=0, manual_progress=35)
        assert compute_progress(manual, [], TODAY) == pytest.approx(0.35)

    def test_milestone_without_anything_is_zero(self) -> None:
        bare = replace(MILESTONE, steps_total=0, steps_done=0)
        assert compute_progress(bare, [], TODAY) == 0.0

    def test_completed_goal_is_full(self) -> None:
        done = replace(TARGET, status=GoalStatus.COMPLETED)
        assert compute_progress(done, [], TODAY) == 1.0

    def test_weekly_habit_counts_done_days_this_week(self) -> None:
        # Mon 12 and Tue 13 this week; Sun 11 belongs to last week
        got = compute_progress(WEEKLY_HABIT, entries((11, 1), (12, 1), (13, 1)), TODAY)
        assert got == pytest.approx(0.5)

    def test_daily_habit_is_done_or_not_today(self) -> None:
        assert compute_progress(DAILY_HABIT, entries((13, 1)), TODAY) == 0.0
        assert compute_progress(DAILY_HABIT, entries((14, 1)), TODAY) == 1.0

    def test_habit_respects_minimum_daily_value(self) -> None:
        strict = replace(DAILY_HABIT, min_daily_value=Decimal(20))
        assert compute_progress(strict, entries((14, 15)), TODAY) == 0.0
        assert compute_progress(strict, entries((14, 20)), TODAY) == 1.0

    def test_future_entries_are_ignored(self) -> None:
        assert compute_progress(TARGET, entries((20, 30)), TODAY) == 0.0


class TestExpectedProgress:
    @pytest.mark.parametrize(
        ("today", "expected"),
        [
            (date(2026, 9, 20), 0.0),  # before start
            (date(2026, 10, 1), 0.0),
            (date(2026, 10, 16), 0.5),
            (date(2026, 10, 31), 1.0),
            (date(2026, 11, 5), 1.0),  # past the deadline
        ],
    )
    def test_linear_pace_between_start_and_deadline(self, today: date, expected: float) -> None:
        assert expected_progress(TARGET, today) == pytest.approx(expected)

    def test_zero_length_span_is_fully_expected(self) -> None:
        same_day = replace(TARGET, start_date=TODAY, deadline=TODAY)
        assert expected_progress(same_day, TODAY) == 1.0

    def test_none_without_deadline_or_for_habits(self) -> None:
        assert expected_progress(replace(TARGET, deadline=None), TODAY) is None
        assert expected_progress(WEEKLY_HABIT, TODAY) is None


class TestPaceGap:
    def test_behind_pace(self) -> None:
        # Oct 16 → expected 0.5; actual 6/30 = 0.2 → 0.3 behind
        gap = pace_gap(TARGET, entries((2, 6)), date(2026, 10, 16))
        assert gap == pytest.approx(0.3)

    def test_ahead_of_pace_is_zero(self) -> None:
        assert pace_gap(TARGET, entries((2, 20)), date(2026, 10, 16)) == 0.0

    def test_no_deadline_has_no_pace(self) -> None:
        assert pace_gap(replace(TARGET, deadline=None), [], TODAY) is None


@pytest.mark.parametrize(
    ("value", "minimum", "counts"),
    [(Decimal(0), None, False), (Decimal("0.5"), None, True), (Decimal(19), Decimal(20), False)],
)
def test_entry_counts(value: Decimal, minimum: Decimal | None, counts: bool) -> None:
    habit = replace(DAILY_HABIT, min_daily_value=minimum)
    assert entry_counts(habit, value) is counts


class TestSummaryLabel:
    def test_target_label_formats_numbers_and_unit(self) -> None:
        s = summarize(TARGET, entries((2, 5), (3, "7.5")), TODAY)
        assert s.label == "12.5 / 30 applications"
        assert s.last_entry_date == date(2026, 10, 3)

    def test_target_label_without_unit(self) -> None:
        s = summarize(replace(TARGET, unit=None), entries((2, 12)), TODAY)
        assert s.label == "12 / 30"

    def test_milestone_labels(self) -> None:
        assert summarize(MILESTONE, [], TODAY).label == "2 / 5 steps"
        manual = replace(MILESTONE, steps_total=0, steps_done=0, manual_progress=35)
        assert summarize(manual, [], TODAY).label == "35%"

    def test_habit_labels(self) -> None:
        assert summarize(WEEKLY_HABIT, entries((12, 1)), TODAY).label == "1 / 4 this week"
        monthly = replace(WEEKLY_HABIT, cadence=Cadence.MONTHLY, cadence_target=Decimal(10))
        assert summarize(monthly, entries((2, 1), (12, 1)), TODAY).label == "2 / 10 this month"
        assert summarize(DAILY_HABIT, entries((14, 1)), TODAY).label == "Done today"
        assert summarize(DAILY_HABIT, [], TODAY).label == "Not done yet today"

    def test_summary_carries_pace(self) -> None:
        s = summarize(TARGET, entries((2, 6)), date(2026, 10, 16))
        assert s.expected == pytest.approx(0.5)
        assert s.pace_gap == pytest.approx(0.3)


# --- roll-up from subtasks ----------------------------------------------------------------------

from app.services.progress import Rolled, rollup  # noqa: E402

A, A1, A2, A3 = "A", "A1", "A2", "A3"
CHILDREN = {A: [A1, A2, A3]}


def _statuses(**over: GoalStatus) -> dict[str, GoalStatus]:
    return {g: over.get(g, GoalStatus.ACTIVE) for g in (A, A1, A2, A3)}


def test_rollup_is_the_plain_average_of_subtasks() -> None:
    own = {A: 0.9, A1: 0.0, A2: 0.3, A3: 0.0}
    out = rollup(own, _statuses(), CHILDREN, [A])
    assert out[A] == Rolled(progress=pytest.approx(0.1), source="subtasks", counted=3)


def test_rollup_counts_a_completed_subtask_in_full() -> None:
    own = {A: 0.0, A1: 0.0, A2: 0.3, A3: 0.2}
    out = rollup(own, _statuses(A3=GoalStatus.COMPLETED), CHILDREN, [A])
    assert out[A].progress == pytest.approx(1.3 / 3)


def test_rollup_recurses_through_nested_subtasks() -> None:
    own = {A: 0.0, A1: 0.7, A2: 0.0, A3: 0.0, "A11": 1.0, "A12": 0.0}
    statuses = _statuses() | {"A11": GoalStatus.ACTIVE, "A12": GoalStatus.ACTIVE}
    out = rollup(own, statuses, CHILDREN | {A1: ["A11", "A12"]}, [A])
    assert out[A1] == Rolled(progress=pytest.approx(0.5), source="subtasks", counted=2)
    assert out[A].progress == pytest.approx(0.5 / 3)


def test_rollup_leaves_out_cancelled_and_failed_subtasks() -> None:
    own = {A: 0.0, A1: 0.6, A2: 0.3, A3: 0.9}
    out = rollup(own, _statuses(A2=GoalStatus.CANCELLED, A3=GoalStatus.FAILED), CHILDREN, [A])
    assert out[A] == Rolled(progress=pytest.approx(0.6), source="subtasks", counted=1)


def test_rollup_falls_back_to_own_progress_when_no_subtask_counts() -> None:
    own = {A: 0.4, A1: 1.0, A2: 1.0, A3: 1.0}
    statuses = _statuses(A1=GoalStatus.CANCELLED, A2=GoalStatus.FAILED, A3=GoalStatus.CANCELLED)
    assert rollup(own, statuses, CHILDREN, [A])[A] == Rolled(progress=0.4, source="own", counted=0)


def test_a_completed_parent_is_done_whatever_its_subtasks_say() -> None:
    own = {A: 1.0, A1: 0.0, A2: 0.0, A3: 0.0}
    out = rollup(own, _statuses(A=GoalStatus.COMPLETED), CHILDREN, [A])
    assert out[A].progress == 1.0


def test_a_goal_without_subtasks_keeps_its_own_progress() -> None:
    assert rollup({"x": 0.25}, {"x": GoalStatus.ACTIVE}, {}, ["x"])["x"] == Rolled(0.25, "own", 0)
