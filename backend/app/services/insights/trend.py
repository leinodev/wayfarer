"""Is a habit (or a check-in metric) getting better or worse week over week?"""

import numpy as np
import pandas as pd
from scipy.stats import linregress

from app.models import Cadence, GoalStatus
from app.services.insights.frame import AnalysisFrame
from app.services.insights.types import Insight, InsightKind, Severity, num, pct

MIN_WEEKS = 6
MAX_WEEKS = 12
P_MAX = 0.10
#: Change over 4 weeks that's worth mentioning.
HABIT_CHANGE = 0.10
METRIC_CHANGE = {"mood": 0.3, "energy": 0.3, "stress": 0.3, "productivity": 0.3, "sleep_hours": 0.5}
MIN_CHECKINS_PER_WEEK = 3
LABELS = {
    "mood": "mood",
    "energy": "energy",
    "stress": "stress",
    "productivity": "productivity",
    "sleep_hours": "sleep",
}


def _week_start(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    return index - pd.to_timedelta(index.weekday, unit="D")


def _complete_weeks(series: pd.Series, today: pd.Timestamp) -> pd.core.groupby.SeriesGroupBy:  # type: ignore[name-defined]
    current = _week_start(pd.DatetimeIndex([today]))[0]
    s = series[series.index < current]
    return s.groupby(_week_start(pd.DatetimeIndex(s.index)))


def _fit(y: np.ndarray) -> tuple[float, float, np.ndarray] | None:
    if len(y) < MIN_WEEKS or np.ptp(y) == 0:
        return None
    x = np.arange(len(y))
    fit = linregress(x, y)
    return float(fit.slope) * 4, float(fit.pvalue), fit.intercept + fit.slope * x


def _habit_trends(frame: AnalysisFrame) -> list[Insight]:
    out = []
    today = pd.Timestamp(frame.today)
    for goal in frame.habits():
        if goal.status != GoalStatus.ACTIVE or goal.cadence == Cadence.MONTHLY:
            continue
        weeks = _complete_weeks(frame.done[goal.id], today)
        full = weeks.count()
        full = full[full == 7].index  # only weeks the goal fully existed in
        sums = weeks.sum()[full]
        if goal.cadence == Cadence.WEEKLY:
            rate = (sums / float(goal.cadence_target or 1)).clip(upper=1)
        else:
            rate = sums / 7
        y = rate.to_numpy()[-MAX_WEEKS:]
        fitted = _fit(y)
        if fitted is None:
            continue
        change, p, line = fitted
        if p >= P_MAX or abs(change) < HABIT_CHANGE:
            continue
        up = change > 0
        out.append(
            Insight(
                id=f"trend:{goal.id}:completion",
                kind=InsightKind.TREND,
                severity=Severity.POSITIVE if up else Severity.WARNING,
                title=f"{goal.title} is {'trending up' if up else 'slipping'}",
                detail=(
                    f"Weekly completion went from about {pct(max(0, line[0]))} to "
                    f"{pct(min(1, line[-1]))} over the last {len(y)} weeks."
                ),
                goal_ids=(goal.id,),
                evidence={
                    "weeks": len(y),
                    "change_per_4_weeks": round(change, 3),
                    "p": round(p, 4),
                },
                chart={
                    "type": "line",
                    "labels": [d.date().isoformat() for d in rate.index[-MAX_WEEKS:]],
                    "values": [round(float(v), 2) for v in y],
                },
            )
        )
    return out


def _metric_trends(frame: AnalysisFrame) -> list[Insight]:
    out = []
    today = pd.Timestamp(frame.today)
    for metric, threshold in METRIC_CHANGE.items():
        weeks = _complete_weeks(frame.checkins[metric].dropna(), today)
        counts = weeks.count()
        means = weeks.mean()[counts >= MIN_CHECKINS_PER_WEEK]
        y = means.to_numpy()[-MAX_WEEKS:]
        fitted = _fit(y)
        if fitted is None:
            continue
        change, p, line = fitted
        if p >= P_MAX or abs(change) < threshold:
            continue
        rising = change > 0
        good = rising != (metric == "stress")
        label = LABELS[metric]
        out.append(
            Insight(
                id=f"trend:global:{metric}",
                kind=InsightKind.TREND,
                severity=Severity.POSITIVE if good else Severity.WARNING,
                title=f"Your {label} is {'rising' if rising else 'falling'}",
                detail=(
                    f"Weekly average {label} moved from {num(line[0])} to {num(line[-1])} "
                    f"over the last {len(y)} weeks."
                ),
                metric=metric,
                evidence={
                    "weeks": len(y),
                    "change_per_4_weeks": round(change, 3),
                    "p": round(p, 4),
                },
                chart={
                    "type": "line",
                    "labels": [d.date().isoformat() for d in means.index[-MAX_WEEKS:]],
                    "values": [round(float(v), 2) for v in y],
                },
            )
        )
    return out


def analyze(frame: AnalysisFrame) -> list[Insight]:
    return _habit_trends(frame) + _metric_trends(frame)
