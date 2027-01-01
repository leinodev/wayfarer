"""Insights that need more history than the user has yet, and when each one unlocks.

Day one already has pace forecasts, neglect and streaks. Correlations, weekday patterns and
trends need weeks of data: say how many days are left and why, instead of showing nothing.
"""

from dataclasses import dataclass
from datetime import timedelta

import pandas as pd

from app.services.insights import correlations, trend, weekday
from app.services.insights.frame import AnalysisFrame


@dataclass(frozen=True)
class LockedInsight:
    kind: str
    title: str
    reason: str
    needed: int
    have: int
    unlocks_in_days: int


def locked_insights(checkin_days: int, logged_days: int, checkin_weeks: int) -> list[LockedInsight]:
    out = []
    need = correlations.MIN_N
    if checkin_days < need:
        out.append(
            LockedInsight(
                "correlation",
                "What moves your mood and output",
                f"Correlations need {need} check-ins; you have {checkin_days}.",
                need,
                checkin_days,
                need - checkin_days,
            )
        )
    need = weekday.MIN_DAYS
    if logged_days < need:
        out.append(
            LockedInsight(
                "weekday",
                "Your best and worst weekdays",
                f"Weekday patterns need {need} logged days; you have {logged_days}.",
                need,
                logged_days,
                need - logged_days,
            )
        )
    need = trend.MIN_WEEKS
    if checkin_weeks < need:
        out.append(
            LockedInsight(
                "trend",
                "Where your weeks are heading",
                f"Trends need {need} weeks with {trend.MIN_CHECKINS_PER_WEEK}+ check-ins; "
                f"you have {checkin_weeks}.",
                need,
                checkin_weeks,
                (need - checkin_weeks) * 7,
            )
        )
    return out


def checkin_weeks(frame: AnalysisFrame) -> int:
    """Complete weeks (Monday to Sunday, before this one) with enough check-ins for trends."""
    checkins = frame.checkins
    if checkins.empty:
        return 0
    days = pd.DatetimeIndex(checkins.dropna(how="all").index)
    this_week = pd.Timestamp(frame.today - timedelta(days=frame.today.weekday()))
    days = days[days < this_week]
    if days.empty:
        return 0
    starts = days - pd.to_timedelta(days.weekday, unit="D")
    counts = pd.Series(1, index=starts).groupby(level=0).sum()
    return int((counts >= trend.MIN_CHECKINS_PER_WEEK).sum())


def locked_for(frame: AnalysisFrame) -> list[LockedInsight]:
    return locked_insights(
        int(frame.meta["checkin_days"]), int(frame.meta["logged_days"]), checkin_weeks(frame)
    )
