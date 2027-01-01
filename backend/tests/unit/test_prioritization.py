from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models import Cadence, Effort, GoalKind, GoalStatus
from app.services.prioritization import GoalContext, Reason, ScoredGoal, score_goal, sort_key
from app.services.progress import GoalSnapshot

TODAY = date(2026, 10, 14)  # Wednesday


def target(
    priority: int = 3, deadline: date | None = None, start: date = date(2026, 10, 1), **kw: object
) -> GoalContext:
    snap = GoalSnapshot(
        kind=GoalKind.TARGET,
        status=GoalStatus.ACTIVE,
        start_date=start,
        deadline=deadline,
        target_value=Decimal(10),
    )
    return GoalContext(snapshot=snap, priority=priority, last_activity=TODAY, **kw)  # type: ignore[arg-type]


def weekly_habit(priority: int = 3, per_week: int = 4) -> GoalContext:
    snap = GoalSnapshot(
        kind=GoalKind.HABIT,
        status=GoalStatus.ACTIVE,
        start_date=date(2026, 9, 1),
        cadence=Cadence.WEEKLY,
        cadence_target=Decimal(per_week),
    )
    return GoalContext(snapshot=snap, priority=priority, last_activity=TODAY)


def days(*offsets: int, value: float = 1) -> list[tuple[date, Decimal]]:
    """Entries on TODAY - offset."""
    return [(TODAY - timedelta(days=o), Decimal(str(value))) for o in offsets]


def score(
    ctx: GoalContext, entries: list[tuple[date, Decimal]] | None = None, today: date = TODAY
) -> ScoredGoal:
    result = score_goal(ctx, entries or [], today)
    assert result is not None
    return result


def in_days(n: int) -> date:
    return TODAY + timedelta(days=n)


class TestOrdering:
    def test_higher_priority_wins_at_equal_deadline(self) -> None:
        assert score(target(1, in_days(2))).score > score(target(3, in_days(2))).score

    def test_overdue_beats_a_distant_critical_goal(self) -> None:
        assert score(target(2, in_days(-1))).score > score(target(1, in_days(30))).score

    def test_behind_pace_beats_on_pace(self) -> None:
        ctx = target(2, in_days(10))
        behind = score(ctx, days(10, value=1))  # 1/10 done, ~57% expected
        on_pace = score(ctx, days(10, value=7))
        assert behind.score > on_pace.score

    def test_closer_deadline_wins(self) -> None:
        assert score(target(3, in_days(3))).score > score(target(3, in_days(20))).score

    def test_habit_pressure_grows_as_the_week_runs_out(self) -> None:
        habit = weekly_habit()
        wednesday = score(habit, days(1, 2))  # 2 of 4 done, 5 days left
        sunday = score(habit, days(1, 2), today=date(2026, 10, 18))  # 2 of 4 done, 1 day left
        assert sunday.score > wednesday.score

    def test_completed_weekly_habit_sinks_to_the_bottom(self) -> None:
        done = score(weekly_habit(priority=1), days(0, 1, 2))  # 3 of 4 so far
        finished = score(weekly_habit(priority=1, per_week=3), days(0, 1, 2))
        assert finished.state == "habit_done"
        assert finished.score == 0
        assert done.score > finished.score
        assert score(target(4)).score > finished.score

    def test_blocked_goal_is_demoted_and_says_why(self) -> None:
        blocked = score(target(1, in_days(5), blocked_by="Get my visa done"))
        free = score(target(2, in_days(5)))
        assert free.score > blocked.score
        assert blocked.reasons[0] == Reason("Blocked by Get my visa done", "neutral")

    def test_small_effort_breaks_ties(self) -> None:
        small = score(target(3, in_days(5), effort=Effort.S))
        normal = score(target(3, in_days(5)))
        assert small.score > normal.score


class TestExclusions:
    @pytest.mark.parametrize(
        "status", [GoalStatus.PAUSED, GoalStatus.COMPLETED, GoalStatus.CANCELLED]
    )
    def test_inactive_goals_are_excluded(self, status: GoalStatus) -> None:
        ctx = target()
        ctx = replace(ctx, snapshot=replace(ctx.snapshot, status=status))
        assert score_goal(ctx, [], TODAY) is None

    def test_reached_targets_are_excluded(self) -> None:
        assert score_goal(target(), days(1, value=10), TODAY) is None


class TestReasons:
    @pytest.mark.parametrize(
        ("offset", "text", "tone", "state"),
        [
            (-2, "Overdue by 2 days", "danger", "overdue"),
            (-1, "Overdue by 1 day", "danger", "overdue"),
            (0, "Due today", "warn", "due_soon"),
            (1, "Due tomorrow", "warn", "due_soon"),
            (3, "Due in 3 days", "warn", "due_soon"),
            (12, "Due in 12 days", "neutral", "on_track"),
        ],
    )
    def test_deadline(self, offset: int, text: str, tone: str, state: str) -> None:
        # Started today so the pace gap stays out of the way.
        s = score(target(deadline=in_days(offset), start=min(TODAY, in_days(offset))))
        assert s.reasons[0] == Reason(text, tone)  # type: ignore[arg-type]
        assert s.state == state

    def test_behind_pace(self) -> None:
        s = score(target(deadline=in_days(13)), days(1, value=3))  # expected 50%, actual 30%
        assert Reason("20% behind pace", "warn") in s.reasons
        assert s.state == "behind"

    def test_far_behind_pace_is_danger(self) -> None:
        # 30 of 32 days elapsed (94% expected), nothing done.
        s = score(target(deadline=in_days(2), start=date(2026, 9, 14)))
        assert Reason("94% behind pace", "danger") in s.reasons

    def test_habit_remaining(self) -> None:
        s = score(weekly_habit(), days(1, 2))
        assert s.reasons[0] == Reason("2 of 4 left · 5 days left this week", "warn")
        assert s.state == "habit_due"

    def test_habit_done(self) -> None:
        s = score(weekly_habit(per_week=2), days(1, 2))
        assert Reason("Done for this week", "good") in s.reasons

    def test_daily_habit(self) -> None:
        habit = weekly_habit()
        daily = replace(
            habit,
            snapshot=replace(habit.snapshot, cadence=Cadence.DAILY, cadence_target=Decimal(1)),
        )
        assert score(daily).reasons[0] == Reason("Not done yet today", "warn")
        assert score(daily, days(0)).reasons[0] == Reason("Done today", "good")

    def test_untouched(self) -> None:
        s = score(replace(target(), last_activity=TODAY - timedelta(days=9)))
        assert Reason("Not touched in 9 days", "warn") in s.reasons

    def test_never_touched_counts_from_start(self) -> None:
        s = score(replace(target(start=TODAY - timedelta(days=8)), last_activity=None))
        assert Reason("Not touched in 8 days", "warn") in s.reasons

    def test_streak(self) -> None:
        # 2 sessions in each of the previous 3 ISO weeks (offsets 3-9, 10-16, 17-23).
        entries = days(3, 4, 10, 11, 17, 18)
        s = score(weekly_habit(per_week=2), entries)
        assert Reason("Streak: 3 weeks", "good") in s.reasons

    def test_at_most_three_reasons(self) -> None:
        ctx = replace(
            target(1, in_days(1), start=date(2026, 9, 1), blocked_by="Visa"),
            last_activity=TODAY - timedelta(days=20),
        )
        assert len(score(ctx).reasons) == 3


class TestSortModes:
    def items(self) -> list[tuple[str, GoalContext, ScoredGoal]]:
        ctxs = {
            "urgent-low": target(4, in_days(-1)),
            "critical-far": target(1, in_days(40)),
            "high-soon": target(2, in_days(2)),
            "medium-none": target(3),
        }
        return [(name, ctx, score(ctx)) for name, ctx in ctxs.items()]

    def ordered(self, mode: str) -> list[str]:
        return [n for n, c, s in sorted(self.items(), key=lambda it: sort_key(mode, it[1], it[2]))]  # type: ignore[arg-type]

    def test_urgency(self) -> None:
        assert self.ordered("urgency")[0] == "high-soon"

    def test_priority(self) -> None:
        assert self.ordered("priority") == [
            "critical-far",
            "high-soon",
            "medium-none",
            "urgent-low",
        ]

    def test_deadline(self) -> None:
        assert self.ordered("deadline") == [
            "urgent-low",
            "high-soon",
            "critical-far",
            "medium-none",
        ]
