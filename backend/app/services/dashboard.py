"""Chart-ready aggregates for the dashboard. Pure functions over an AnalysisFrame."""

import math
import uuid
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from statistics import fmean
from typing import Any

import numpy as np
import pandas as pd

from app.models import OPEN_STATUSES, Cadence, GoalKind, GoalStatus
from app.services.habits import Entry, completion_rate, current_streak, period_series
from app.services.insights.frame import METRICS, AnalysisFrame, GoalMeta
from app.services.progress import GoalSnapshot, pace_gap

#: A goal within this much of its expected pace counts as on track.
ON_TRACK_TOLERANCE = 0.05
ROLLING_DAYS = 7
ROLLING_MIN = 3
CHART_PERIODS = 12
MAX_BURNUP_POINTS = 400
_WORD = {Cadence.DAILY: "day", Cadence.WEEKLY: "week", Cadence.MONTHLY: "month"}


def _clean(x: float | None, digits: int = 3) -> float | None:
    return (
        None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), digits)
    )


def _snapshot(frame: AnalysisFrame, goal: GoalMeta) -> GoalSnapshot:
    return GoalSnapshot(
        kind=goal.kind,
        status=goal.status,
        start_date=goal.start_date,
        deadline=goal.deadline,
        target_value=goal.target_value,
        unit=goal.unit,
        steps_total=goal.steps_total,
        steps_done=len([d for d in frame.step_dates[goal.id] if d <= frame.today]),
    )


def _habit_rate(goal: GoalMeta, entries: Sequence[Entry], start: date, end: date) -> float | None:
    first = max(goal.start_date, start)
    if first > end:
        return None
    periods = period_series(
        goal.cadence or Cadence.DAILY,
        goal.cadence_target or Decimal(1),
        entries,
        first,
        end,
        goal.min_daily_value,
    )
    return completion_rate(periods)


def summary(frame: AnalysisFrame) -> dict[str, Any]:
    today, start = frame.today, frame.start
    active = [g for g in frame.goals.values() if g.status == GoalStatus.ACTIVE]

    paced = [g for g in active if g.kind != GoalKind.HABIT and g.deadline is not None]
    on_track = [
        g
        for g in paced
        if (pace_gap(_snapshot(frame, g), frame.entries[g.id], today) or 0) <= ON_TRACK_TOLERANCE
    ]

    habits = [g for g in active if g.kind == GoalKind.HABIT]
    window = len(frame.dates)
    prev_start, prev_end = start - timedelta(days=window), start - timedelta(days=1)
    now_rates = [
        r for g in habits if (r := _habit_rate(g, frame.entries[g.id], start, today)) is not None
    ]
    prev_rates = [
        r
        for g in habits
        if (r := _habit_rate(g, frame.entries[g.id], prev_start, prev_end)) is not None
    ]
    habit_rate = fmean(now_rates) if now_rates else None
    delta = habit_rate - fmean(prev_rates) if habit_rate is not None and prev_rates else None

    checked = frame.checkins.notna().any(axis=1)
    streak, cursor = 0, today
    if not checked.get(pd.Timestamp(today), False):
        cursor -= timedelta(days=1)
    while cursor >= start and checked.get(pd.Timestamp(cursor), False):
        streak += 1
        cursor -= timedelta(days=1)

    best: tuple[int, GoalMeta] | None = None
    for g in habits:
        length = current_streak(
            g.cadence or Cadence.DAILY,
            g.cadence_target or Decimal(1),
            frame.entries[g.id],
            today,
            g.start_date,
            g.min_daily_value,
        )
        if length and (best is None or length > best[0]):
            best = (length, g)
    best_streak = (
        {
            "goal_id": best[1].id,
            "title": best[1].title,
            "length": best[0],
            "unit": _WORD[best[1].cadence or Cadence.DAILY],
        }
        if best
        else None
    )

    return {
        "active_goals": len(active),
        "on_track_pct": round(len(on_track) / len(paced), 3) if paced else None,
        "habit_rate": _clean(habit_rate),
        "habit_rate_delta": _clean(delta),
        "checkin_streak": streak,
        "entries_logged": sum(
            1 for es in frame.entries.values() for d, v in es if start <= d <= today and v > 0
        ),
        "goals_completed": sum(
            1 for g in frame.goals.values() if g.completed_on and start <= g.completed_on <= today
        ),
        "best_streak": best_streak,
    }


def activity(frame: AnalysisFrame) -> list[dict[str, Any]]:
    touched = pd.Series(0, index=frame.dates)
    for table in (frame.done, frame.activity):
        if not table.empty:
            touched = touched.add((table == 1).sum(axis=1), fill_value=0)
    return [
        {"date": ts.date(), "count": int(touched[ts]), "value": round(float(frame.output[ts]), 4)}
        for ts in frame.dates
    ]


def habit_periods(frame: AnalysisFrame) -> list[dict[str, Any]]:
    out = []
    for g in frame.habits():
        if g.status not in OPEN_STATUSES:
            continue
        target = g.cadence_target or Decimal(1)
        first = max(g.start_date, frame.start)
        periods = period_series(
            g.cadence or Cadence.DAILY,
            target,
            frame.entries[g.id],
            first,
            frame.today,
            g.min_daily_value,
        )[-CHART_PERIODS:]
        out.append(
            {
                "goal_id": g.id,
                "title": g.title,
                "cadence": g.cadence,
                "target": float(target),
                "periods": [
                    {
                        "start": p.start,
                        "end": p.end,
                        "done": p.done,
                        "met": p.met,
                        "partial": p.partial,
                    }
                    for p in periods
                ],
            }
        )
    return out


def weekday_profile(
    frame: AnalysisFrame, goal_id: uuid.UUID | None = None
) -> list[float | None] | None:
    """Share of days each weekday (Mon..Sun) a habit was done; averaged over habits."""
    ids = [goal_id] if goal_id is not None else [g.id for g in frame.habits()]
    profiles = []
    for gid in ids:
        if gid not in frame.done.columns:
            continue
        col = frame.done[gid].dropna()
        col = col[col.index < pd.Timestamp(frame.today)]
        if len(col) < 7:
            continue
        weekdays = pd.DatetimeIndex(col.index).weekday
        profiles.append(
            [col[weekdays == d].mean() if (weekdays == d).any() else np.nan for d in range(7)]
        )
    if not profiles:
        return None
    means = np.nanmean(np.array(profiles, dtype=float), axis=0)
    return [_clean(float(m)) for m in means]


def checkin_series(frame: AnalysisFrame) -> list[dict[str, Any]]:
    raw = frame.checkins[list(METRICS)].to_numpy(dtype=float)
    avg = (
        frame.checkins[list(METRICS)]
        .rolling(ROLLING_DAYS, min_periods=ROLLING_MIN)
        .mean()
        .to_numpy(dtype=float)
    )
    rows = []
    for i, ts in enumerate(frame.dates):
        row: dict[str, Any] = {"date": ts.date()}
        for j, metric in enumerate(METRICS):
            row[metric] = _clean(float(raw[i, j]), 1)
            row[f"{metric}_avg"] = _clean(float(avg[i, j]), 3)
        rows.append(row)
    return rows


def burnup(
    *,
    kind: GoalKind,
    start: date,
    deadline: date | None,
    target: Decimal | None,
    entries: Sequence[Entry],
    step_dates: Sequence[date],
    steps_total: int,
    today: date,
) -> list[dict[str, Any]]:
    """Cumulative progress per day vs. a straight line from start to deadline."""
    end = max(today, deadline or today)
    total = steps_total if kind == GoalKind.MILESTONE else float(target or 0)
    span = (deadline - start).days if deadline else None
    n = (end - start).days + 1
    stride = max(1, math.ceil(n / MAX_BURNUP_POINTS))
    offsets = list(range(0, n, stride))
    if offsets[-1] != n - 1:
        offsets.append(n - 1)
    today_offset = (today - start).days
    if 0 <= today_offset < n and today_offset not in offsets:
        offsets = sorted({*offsets, today_offset})

    points = []
    for off in offsets:
        d = start + timedelta(days=off)
        if d <= today:
            if kind == GoalKind.MILESTONE:
                actual: float | None = float(sum(1 for s in step_dates if s <= d))
            else:
                actual = round(float(sum(v for e, v in entries if e <= d)), 3)
        else:
            actual = None
        if span is None or not total:
            ideal = None
        elif span <= 0:
            ideal = float(total)
        else:
            ideal = round(float(total) * min(1.0, max(0.0, off / span)), 3)
        points.append({"date": d, "actual": actual, "ideal": ideal})
    return points
