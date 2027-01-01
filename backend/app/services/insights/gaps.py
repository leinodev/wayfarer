"""Gaps (runs of missed periods) and streaks for habits."""

from statistics import median

import numpy as np

from app.models import OPEN_STATUSES, Cadence, GoalStatus
from app.services.habits import PeriodStat, current_streak, longest_streak, period_series
from app.services.insights.frame import AnalysisFrame, GoalMeta
from app.services.insights.types import Insight, InsightKind, Severity, plural

#: Need this many complete periods before saying anything about gaps.
MIN_COMPLETE_PERIODS = 3
MIN_GAP = 2
MIN_STREAK = 3
CHART_PERIODS = 12
_WORD = {Cadence.DAILY: "day", Cadence.WEEKLY: "week", Cadence.MONTHLY: "month"}


def _runs(complete: list[PeriodStat]) -> list[tuple[int, int]]:
    """(first index, length) of each run of consecutive unmet periods."""
    runs, start = [], None
    for i, p in enumerate(complete):
        if not p.met and start is None:
            start = i
        elif p.met and start is not None:
            runs.append((start, i - start))
            start = None
    if start is not None:
        runs.append((start, len(complete) - start))
    return runs


def _habit_insights(frame: AnalysisFrame, goal: GoalMeta) -> list[Insight]:
    cadence = goal.cadence or Cadence.DAILY
    target = goal.cadence_target or 1
    first, _ = frame.span(goal)
    entries = frame.entries[goal.id]
    periods = period_series(cadence, target, entries, first, frame.today, goal.min_daily_value)  # type: ignore[arg-type]
    complete = [p for p in periods if not p.partial]
    if len(complete) < MIN_COMPLETE_PERIODS:
        return []

    word = _WORD[cadence]
    recent = periods[-CHART_PERIODS:]
    chart = {
        "type": "bars",
        "labels": [p.start.isoformat() for p in recent],
        "values": [p.done for p in recent],
        "target": float(target),
    }
    runs = _runs(complete)
    current = runs[-1][1] if runs and runs[-1][0] + runs[-1][1] == len(complete) else 0
    past = [length for _, length in (runs[:-1] if current else runs)]
    usual = float(np.percentile(past, 90)) if past else 0.0
    out: list[Insight] = []

    if current >= MIN_GAP and goal.status == GoalStatus.ACTIVE:
        last_met = next((p for p in reversed(complete) if p.met), None)
        unusual = current >= MIN_STREAK and current > usual
        since = f"since {last_met.end:%b %d}" if last_met else "since you started"
        typical = (
            f"Your gaps are usually {plural(round(median(past)), word)}."
            if past
            else f"This is your first gap of more than a {word}."
        )
        out.append(
            Insight(
                id=f"gap:{goal.id}:current",
                kind=InsightKind.GAP,
                severity=Severity.CRITICAL if unusual else Severity.WARNING,
                title=f"{plural(current, word)} without {goal.title}",
                detail=f"You haven't hit your {goal.title} target {since}. {typical}",
                goal_ids=(goal.id,),
                evidence={
                    "length": current,
                    "usual_p90": round(usual, 1),
                    "periods": len(complete),
                },
                chart=chart,
            )
        )

    finished = [(i, n) for i, n in runs if not (current and i + n == len(complete))]
    if finished:
        i, length = max(finished, key=lambda r: r[1])
        if length >= MIN_GAP:
            start, end = complete[i].start, complete[i + length - 1].end
            out.append(
                Insight(
                    id=f"gap:{goal.id}:longest",
                    kind=InsightKind.GAP,
                    severity=Severity.INFO,
                    title=(
                        f"Longest {goal.title} gap: {plural(length, word)} "
                        f"({start:%b %d}–{end:%b %d})"
                    ),
                    detail=(
                        f"Your longest break in this period. Looking at what happened around "
                        f"{start:%b %d} can show what knocks the habit off track."
                    ),
                    goal_ids=(goal.id,),
                    evidence={"length": length, "start": start.isoformat(), "end": end.isoformat()},
                    chart=chart,
                )
            )

    streak = current_streak(cadence, target, entries, frame.today, first, goal.min_daily_value)  # type: ignore[arg-type]
    best = longest_streak(periods)
    if streak >= MIN_STREAK and goal.status == GoalStatus.ACTIVE:
        record = (
            "That's your personal best in this window."
            if streak >= best
            else f"Your best here is {plural(best, word)}."
        )
        out.append(
            Insight(
                id=f"streak:{goal.id}:current",
                kind=InsightKind.STREAK,
                severity=Severity.POSITIVE,
                title=f"{streak}-{word} streak on {goal.title}",
                detail=f"You've hit your target {plural(streak, word)} in a row. {record}",
                goal_ids=(goal.id,),
                evidence={"length": streak, "best": best},
                chart=chart,
            )
        )
    return out


def analyze(frame: AnalysisFrame) -> list[Insight]:
    out: list[Insight] = []
    for goal in frame.habits():
        if goal.status in OPEN_STATUSES:
            out.extend(_habit_insights(frame, goal))
    return out
