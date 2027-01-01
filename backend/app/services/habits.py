"""Habit periods. Pure functions: no database access."""

import calendar
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from app.models import Cadence

Entry = tuple[date, Decimal]


def period_bounds(cadence: Cadence, day: date) -> tuple[date, date]:
    """Inclusive (start, end) of the period containing `day`. Weeks are ISO (Mon–Sun)."""
    if cadence == Cadence.DAILY:
        return day, day
    if cadence == Cadence.WEEKLY:
        start = day - timedelta(days=day.weekday())
        return start, start + timedelta(days=6)
    last = calendar.monthrange(day.year, day.month)[1]
    return day.replace(day=1), day.replace(day=last)


def counts_as_done(value: Decimal, min_daily_value: Decimal | None = None) -> bool:
    return value > 0 and (min_daily_value is None or value >= min_daily_value)


def done_days_in_period(
    entries: Sequence[Entry], start: date, end: date, min_daily_value: Decimal | None = None
) -> int:
    """Number of distinct days in [start, end] whose entry qualifies as done."""
    return len({d for d, v in entries if start <= d <= end and counts_as_done(v, min_daily_value)})


def current_streak(
    cadence: Cadence,
    target: Decimal,
    entries: Sequence[Entry],
    today: date,
    start_date: date,
    min_daily_value: Decimal | None = None,
) -> int:
    """Consecutive periods that met the target, ending now. The current period counts only
    once met; an unfinished current period never breaks the streak."""

    def met(start: date, end: date) -> bool:
        return done_days_in_period(entries, start, end, min_daily_value) >= target

    current_start, _ = period_bounds(cadence, today)
    streak = 1 if met(current_start, today) else 0
    cursor = current_start - timedelta(days=1)
    while cursor >= start_date:
        start, end = period_bounds(cadence, cursor)
        if not met(start, end):
            break
        streak += 1
        cursor = start - timedelta(days=1)
    return streak


@dataclass(frozen=True)
class PeriodStat:
    start: date
    end: date
    done: int
    met: bool
    #: Truncated by the goal start or still in progress, and not (yet) met: it neither
    #: counts against the habit nor breaks a streak.
    partial: bool


def period_series(
    cadence: Cadence,
    target: Decimal,
    entries: Sequence[Entry],
    start: date,
    today: date,
    min_daily_value: Decimal | None = None,
) -> list[PeriodStat]:
    """Every period from the one containing `start` to the one containing `today`."""
    out: list[PeriodStat] = []
    cursor = start
    while cursor <= today:
        p_start, p_end = period_bounds(cadence, cursor)
        done = done_days_in_period(entries, max(p_start, start), min(p_end, today), min_daily_value)
        met = done >= target
        truncated = p_start < start or p_end >= today  # before the goal, or still running
        out.append(PeriodStat(p_start, p_end, done, met, partial=truncated and not met))
        cursor = p_end + timedelta(days=1)
    return out


def longest_streak(periods: Sequence[PeriodStat]) -> int:
    best = run = 0
    for p in periods:
        if p.met:
            run += 1
            best = max(best, run)
        elif not p.partial:
            run = 0
    return best


def completion_rate(periods: Sequence[PeriodStat]) -> float | None:
    complete = [p for p in periods if not p.partial]
    if not complete:
        return None
    return sum(p.met for p in complete) / len(complete)
