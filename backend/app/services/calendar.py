"""The calendar read model: goal spans, activity and habit periods in a date range.
Pure: no database access."""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from app.models import OPEN_STATUSES, Cadence, GoalKind, GoalStatus
from app.schemas.calendar import (
    ActivityOut,
    ArtefactCreatedOut,
    CalendarGoalOut,
    CalendarOut,
    HabitPeriodOut,
)
from app.services.habits import Entry, done_days_in_period, period_bounds

#: Longest range one calendar request may cover (a year view plus padding).
MAX_CALENDAR_DAYS = 400


@dataclass(frozen=True)
class CalendarGoalData:
    id: uuid.UUID
    title: str
    group_id: uuid.UUID
    parent_goal_id: uuid.UUID | None
    kind: GoalKind
    status: GoalStatus
    priority: int
    tags: list[str]
    start_date: date
    deadline: date | None
    completed_on: date | None
    progress: float
    expected_progress: float | None
    pace_gap: float | None
    progress_label: str
    unit: str | None
    cadence: Cadence | None
    cadence_target: Decimal | None
    min_daily_value: Decimal | None


@dataclass(frozen=True)
class Span:
    start: date
    end: date
    open_ended: bool
    overdue_days: int


def goal_span(goal: CalendarGoalData, today: date) -> Span:
    """Start to deadline. Without one: to completion, to today while still open, or a single
    day for a cancelled or failed goal. An active goal past its deadline is overdue by whole
    days."""
    if goal.deadline is not None:
        late = goal.status == GoalStatus.ACTIVE and today > goal.deadline
        return Span(
            goal.start_date, goal.deadline, False, (today - goal.deadline).days if late else 0
        )
    if goal.completed_on is not None:
        return Span(goal.start_date, max(goal.start_date, goal.completed_on), False, 0)
    if goal.status in OPEN_STATUSES:
        return Span(goal.start_date, max(goal.start_date, today), True, 0)
    return Span(goal.start_date, goal.start_date, False, 0)


def overlaps(goal: CalendarGoalData, span: Span, start: date, end: date) -> bool:
    """The span (with its overdue tail) touches [start, end], or the goal was completed in it."""
    tail_end = span.end + timedelta(days=span.overdue_days)
    if span.start <= end and tail_end >= start:
        return True
    return goal.completed_on is not None and start <= goal.completed_on <= end


def habit_periods_in_range(
    goal: CalendarGoalData, entries: Sequence[Entry], start: date, end: date, today: date
) -> list[HabitPeriodOut]:
    """Every cadence period overlapping [start, end] from the goal's first period up to the
    current one. `done` counts the whole period, including days outside the range."""
    if goal.cadence is None:
        return []
    target = int(goal.cadence_target or 1)
    cursor = max(start, period_bounds(goal.cadence, goal.start_date)[0])
    last = min(end, today)
    out: list[HabitPeriodOut] = []
    for _ in range(MAX_CALENDAR_DAYS + 1):  # bounded even for a daily habit over a full range
        if cursor > last:
            break
        p_start, p_end = period_bounds(goal.cadence, cursor)
        done = done_days_in_period(entries, p_start, p_end, goal.min_daily_value)
        out.append(
            HabitPeriodOut(
                goal_id=goal.id,
                start=p_start,
                end=p_end,
                target=target,
                done=done,
                met=done >= target,
            )
        )
        cursor = p_end + timedelta(days=1)
    return out


def _goal_out(goal: CalendarGoalData, span: Span) -> CalendarGoalOut:
    return CalendarGoalOut(
        id=goal.id,
        title=goal.title,
        group_id=goal.group_id,
        parent_goal_id=goal.parent_goal_id,
        kind=goal.kind,
        status=goal.status,
        priority=goal.priority,
        tags=goal.tags,
        start_date=goal.start_date,
        deadline=goal.deadline,
        completed_on=goal.completed_on,
        span_start=span.start,
        span_end=span.end,
        open_ended=span.open_ended,
        overdue_days=span.overdue_days,
        progress=goal.progress,
        expected_progress=goal.expected_progress,
        pace_gap=goal.pace_gap,
        progress_label=goal.progress_label,
        unit=goal.unit,
        cadence=goal.cadence,
        cadence_target=float(goal.cadence_target) if goal.cadence_target is not None else None,
    )


def build_calendar(
    goals: Sequence[CalendarGoalData],
    entries_by_goal: Mapping[uuid.UUID, Sequence[Entry]],
    checkin_dates: Sequence[date],
    start: date,
    end: date,
    today: date,
    *,
    artefacts_created: Sequence[ArtefactCreatedOut] = (),
) -> CalendarOut:
    """The goals that touch [start, end] (by span start, then priority, then title), the
    progress logged on them in the range, and the periods of the habits among them."""
    placed = [(g, s) for g in goals if overlaps(g, s := goal_span(g, today), start, end)]
    placed.sort(key=lambda gs: (gs[1].start, gs[0].priority, gs[0].title.lower()))
    kept = [g for g, _ in placed]
    activity = sorted(
        (
            ActivityOut(date=day, goal_id=g.id, value=float(value))
            for g in kept
            for day, value in entries_by_goal.get(g.id, [])
            if start <= day <= end
        ),
        key=lambda a: (a.date, str(a.goal_id)),
    )
    periods = [
        p
        for g in kept
        if g.kind == GoalKind.HABIT
        for p in habit_periods_in_range(g, entries_by_goal.get(g.id, []), start, end, today)
    ]
    return CalendarOut(
        range_from=start,
        range_to=end,
        today=today,
        goals=[_goal_out(g, s) for g, s in placed],
        activity=activity,
        habit_periods=periods,
        checkin_dates=sorted(d for d in checkin_dates if start <= d <= end),
        artefacts_created=[a for a in artefacts_created if start <= a.date <= end],
    )
