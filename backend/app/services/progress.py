"""Goal progress and pace. Pure functions over plain snapshots: no database access."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

from app.models import Cadence, GoalKind, GoalStatus
from app.services.habits import Entry, counts_as_done, done_days_in_period, period_bounds

if TYPE_CHECKING:
    from app.models import Goal

_PERIOD_WORD = {Cadence.WEEKLY: "this week", Cadence.MONTHLY: "this month"}


@dataclass(frozen=True)
class GoalSnapshot:
    kind: GoalKind
    status: GoalStatus
    start_date: date
    deadline: date | None = None
    target_value: Decimal | None = None
    unit: str | None = None
    cadence: Cadence | None = None
    cadence_target: Decimal | None = None
    min_daily_value: Decimal | None = None
    manual_progress: int | None = None
    steps_total: int = 0
    steps_done: int = 0

    @classmethod
    def from_model(cls, goal: "Goal") -> "GoalSnapshot":
        """Requires `goal.steps` to be loaded."""
        return cls(
            kind=goal.kind,
            status=goal.status,
            start_date=goal.start_date,
            deadline=goal.deadline,
            target_value=goal.target_value,
            unit=goal.unit,
            cadence=goal.cadence,
            cadence_target=goal.cadence_target,
            min_daily_value=goal.min_daily_value,
            manual_progress=goal.manual_progress,
            steps_total=len(goal.steps),
            steps_done=sum(1 for s in goal.steps if s.done_at is not None),
        )


@dataclass(frozen=True)
class ProgressSummary:
    progress: float
    label: str
    expected: float | None
    pace_gap: float | None
    last_entry_date: date | None


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def _fmt(value: Decimal) -> str:
    return f"{value.normalize():f}"


def entry_counts(goal: GoalSnapshot, value: Decimal) -> bool:
    return counts_as_done(value, goal.min_daily_value)


def _habit_period_done(goal: GoalSnapshot, entries: Sequence[Entry], today: date) -> int:
    start, _ = period_bounds(goal.cadence or Cadence.DAILY, today)
    return done_days_in_period(entries, start, today, goal.min_daily_value)


def _target_total(entries: Sequence[Entry], today: date) -> Decimal:
    return sum((v for d, v in entries if d <= today), Decimal(0))


def compute_progress(goal: GoalSnapshot, entries: Sequence[Entry], today: date) -> float:
    """Progress in [0, 1]. Habits report the current period's completion."""
    if goal.status == GoalStatus.COMPLETED:
        return 1.0
    if goal.kind == GoalKind.TARGET:
        if not goal.target_value:
            return 0.0
        return _clamp(float(_target_total(entries, today) / goal.target_value))
    if goal.kind == GoalKind.MILESTONE:
        if goal.steps_total:
            return _clamp(goal.steps_done / goal.steps_total)
        return _clamp((goal.manual_progress or 0) / 100)
    target = goal.cadence_target or Decimal(1)
    return _clamp(float(_habit_period_done(goal, entries, today) / target))


def expected_progress(goal: GoalSnapshot, today: date) -> float | None:
    """Where a linear pace from start to deadline says you should be."""
    if goal.deadline is None or goal.kind == GoalKind.HABIT:
        return None
    span = (goal.deadline - goal.start_date).days
    if span <= 0:
        return 1.0
    return _clamp((today - goal.start_date).days / span)


def pace_gap(goal: GoalSnapshot, entries: Sequence[Entry], today: date) -> float | None:
    expected = expected_progress(goal, today)
    if expected is None:
        return None
    return max(0.0, expected - compute_progress(goal, entries, today))


def _label(goal: GoalSnapshot, entries: Sequence[Entry], today: date) -> str:
    if goal.kind == GoalKind.TARGET:
        total = _fmt(_target_total(entries, today))
        target = _fmt(goal.target_value or Decimal(0))
        return f"{total} / {target}" + (f" {goal.unit}" if goal.unit else "")
    if goal.kind == GoalKind.MILESTONE:
        if goal.steps_total:
            return f"{goal.steps_done} / {goal.steps_total} steps"
        return f"{goal.manual_progress or 0}%"
    done = _habit_period_done(goal, entries, today)
    if goal.cadence == Cadence.DAILY or goal.cadence is None:
        return "Done today" if done else "Not done yet today"
    target = _fmt(goal.cadence_target or Decimal(1))
    return f"{done} / {target} {_PERIOD_WORD[goal.cadence]}"


def summarize(goal: GoalSnapshot, entries: Sequence[Entry], today: date) -> ProgressSummary:
    past = [(d, v) for d, v in entries if d <= today]
    return ProgressSummary(
        progress=compute_progress(goal, past, today),
        label=_label(goal, past, today),
        expected=expected_progress(goal, today),
        pace_gap=pace_gap(goal, past, today),
        last_entry_date=max((d for d, _ in past), default=None),
    )


# --- roll-up from subtasks ----------------------------------------------------------------------

#: Subtasks that can't progress any further are left out of their parent's average.
_LEFT_OUT = frozenset({GoalStatus.CANCELLED, GoalStatus.FAILED})


@dataclass(frozen=True)
class Rolled:
    progress: float
    source: Literal["own", "subtasks"]
    counted: int


def rollup[K](
    own: Mapping[K, float],
    status: Mapping[K, GoalStatus],
    children: Mapping[K, list[K]],
    roots: Iterable[K],
) -> dict[K, Rolled]:
    """A goal with counted subtasks shows their plain average, nested levels first; otherwise
    its own progress. A completed goal is always done. Returns every goal it visited."""
    out: dict[K, Rolled] = {}

    def visit(goal: K) -> Rolled:
        if goal in out:
            return out[goal]
        counted = [c for c in children.get(goal, []) if status[c] not in _LEFT_OUT]
        child_progress = [visit(c).progress for c in counted]
        for c in children.get(goal, []):
            visit(c)
        if status[goal] == GoalStatus.COMPLETED:
            result = Rolled(1.0, "own", len(counted))
        elif counted:
            result = Rolled(sum(child_progress) / len(counted), "subtasks", len(counted))
        else:
            result = Rolled(own[goal], "own", 0)
        out[goal] = result
        return result

    for root_goal in roots:
        visit(root_goal)
    return out
