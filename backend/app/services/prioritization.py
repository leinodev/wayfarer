"""Urgency scoring for the Today list. Pure functions: no database access.

score = W_PRIORITY[p] x (0.55 x time_pressure + 0.35 x behind_pace + 0.10 x (1 - progress))

The weights are deliberately simple and live here as named constants so they can be tuned
after real use; tests assert orderings rather than exact numbers.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from app.models import Cadence, Effort, GoalKind, GoalStatus
from app.services.habits import Entry, current_streak, done_days_in_period, period_bounds
from app.services.progress import GoalSnapshot, compute_progress, pace_gap

Tone = Literal["danger", "warn", "good", "neutral"]
State = Literal[
    "overdue", "due_soon", "behind", "on_track", "habit_due", "habit_done", "no_deadline"
]
SortMode = Literal["urgency", "priority", "deadline"]

#: Priority 1 (critical) weighs four times priority 4 (low).
W_PRIORITY = {1: 4.0, 2: 3.0, 3: 2.0, 4: 1.0}
#: Blend of the three urgency signals.
W_TIME, W_BEHIND, W_REMAINING = 0.55, 0.35, 0.10
#: Pressure once the deadline has passed (time pressure is 1.0 on the due date itself).
OVERDUE_PRESSURE = 1.5
#: A deadline this many days out halves the pressure.
HALF_PRESSURE_DAYS = 7
#: Pressure for goals without any deadline: low but non-zero.
NO_DEADLINE_PRESSURE = 0.15
#: Blocked goals cannot really be worked on yet.
BLOCKED_FACTOR = 0.3
#: Tiny nudge toward quick wins when everything else is equal.
SMALL_EFFORT_FACTOR = 1.05

SOON_DAYS = 3
BEHIND_REASON_AT = 0.10
BEHIND_DANGER_AT = 0.30
UNTOUCHED_DAYS = 7
STREAK_REASON_AT = 2
MAX_REASONS = 3

_PERIOD_WORD = {Cadence.DAILY: "day", Cadence.WEEKLY: "week", Cadence.MONTHLY: "month"}


@dataclass(frozen=True)
class GoalContext:
    snapshot: GoalSnapshot
    priority: int
    effort: Effort | None = None
    #: Title of an open goal this one waits on (see services.goal_status.is_open_blocker).
    blocked_by: str | None = None
    #: The reason given for a goal blocked by hand.
    blocked_note: str | None = None
    #: Most recent progress entry or checklist completion.
    last_activity: date | None = None


@dataclass(frozen=True)
class Reason:
    text: str
    tone: Tone


@dataclass(frozen=True)
class ScoredGoal:
    score: float
    state: State
    reasons: tuple[Reason, ...]
    progress: float


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _deadline_reason(days_left: int) -> Reason:
    if days_left < 0:
        return Reason(f"Overdue by {_plural(-days_left, 'day')}", "danger")
    if days_left == 0:
        return Reason("Due today", "warn")
    if days_left == 1:
        return Reason("Due tomorrow", "warn")
    return Reason(f"Due in {days_left} days", "warn" if days_left <= SOON_DAYS else "neutral")


def _habit_part(
    goal: GoalSnapshot, entries: Sequence[Entry], today: date
) -> tuple[float, State, Reason, int]:
    cadence = goal.cadence or Cadence.DAILY
    target = goal.cadence_target or Decimal(1)
    start, end = period_bounds(cadence, today)
    done = done_days_in_period(entries, start, today, goal.min_daily_value)
    remaining = max(0, int(target) - done)
    days_left = (end - today).days + 1
    streak = current_streak(cadence, target, entries, today, goal.start_date, goal.min_daily_value)
    if remaining == 0:
        text = (
            "Done today" if cadence == Cadence.DAILY else f"Done for this {_PERIOD_WORD[cadence]}"
        )
        return 0.0, "habit_done", Reason(text, "good"), streak
    if cadence == Cadence.DAILY:
        reason = Reason("Not done yet today", "warn")
    else:
        left = _plural(days_left, "day")
        reason = Reason(
            f"{remaining} of {int(target)} left · {left} left this {_PERIOD_WORD[cadence]}", "warn"
        )
    return min(OVERDUE_PRESSURE, remaining / days_left), "habit_due", reason, streak


def score_goal(ctx: GoalContext, entries: Sequence[Entry], today: date) -> ScoredGoal | None:
    """Score one goal for the Today list, or None if it doesn't belong there."""
    goal = ctx.snapshot
    if goal.status not in (GoalStatus.ACTIVE, GoalStatus.BLOCKED):
        return None
    past = [(d, v) for d, v in entries if d <= today]
    progress = compute_progress(goal, past, today)
    if goal.kind != GoalKind.HABIT and progress >= 1:
        return None

    reasons: list[Reason] = []
    if ctx.blocked_by:
        reasons.append(Reason(f"Blocked by {ctx.blocked_by}", "neutral"))
    elif goal.status == GoalStatus.BLOCKED:
        note = f"Blocked: {ctx.blocked_note}" if ctx.blocked_note else "Blocked"
        reasons.append(Reason(note, "neutral"))

    behind = 0.0
    streak = 0
    if goal.kind == GoalKind.HABIT:
        pressure, state, habit_reason, streak = _habit_part(goal, past, today)
        reasons.append(habit_reason)
        if state == "habit_done":
            progress = 1.0
    else:
        if goal.deadline is None:
            pressure, state = NO_DEADLINE_PRESSURE, "no_deadline"
        else:
            days_left = (goal.deadline - today).days
            pressure = (
                OVERDUE_PRESSURE if days_left < 0 else 1 / (1 + days_left / HALF_PRESSURE_DAYS)
            )
            reasons.append(_deadline_reason(days_left))
            state = (
                "overdue" if days_left < 0 else "due_soon" if days_left <= SOON_DAYS else "on_track"
            )
        behind = pace_gap(goal, past, today) or 0.0
        if behind >= BEHIND_REASON_AT:
            tone: Tone = "danger" if behind >= BEHIND_DANGER_AT else "warn"
            reasons.append(Reason(f"{round(behind * 100)}% behind pace", tone))
            if state == "on_track":
                state = "behind"

    since = ctx.last_activity or goal.start_date
    idle = (today - since).days
    if idle >= UNTOUCHED_DAYS:
        reasons.append(Reason(f"Not touched in {idle} days", "warn"))
    if streak >= STREAK_REASON_AT and goal.cadence:
        reasons.append(Reason(f"Streak: {_plural(streak, _PERIOD_WORD[goal.cadence])}", "good"))

    score = W_PRIORITY.get(ctx.priority, 2.0) * (
        W_TIME * pressure + W_BEHIND * behind + W_REMAINING * (1 - progress)
    )
    if ctx.blocked_by or goal.status == GoalStatus.BLOCKED:
        score *= BLOCKED_FACTOR
    if ctx.effort == Effort.S:
        score *= SMALL_EFFORT_FACTOR
    return ScoredGoal(
        score=score, state=state, reasons=tuple(reasons[:MAX_REASONS]), progress=progress
    )


def sort_key(
    mode: SortMode, ctx: GoalContext, scored: ScoredGoal
) -> tuple[float | int | date, ...]:
    deadline = ctx.snapshot.deadline or date.max
    if mode == "priority":
        return (ctx.priority, deadline, -scored.score)
    if mode == "deadline":
        return (deadline, ctx.priority, -scored.score)
    return (-scored.score, deadline, ctx.priority)
