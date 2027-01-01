"""Day-of-week patterns: habits skipped on a particular weekday, most productive weekday."""

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, kruskal

from app.models import OPEN_STATUSES, Cadence
from app.services.insights.frame import AnalysisFrame
from app.services.insights.types import Insight, InsightKind, Severity, pct

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
SHORT = [d[:3] for d in DAYS]
MIN_DAYS = 28
P_MAX = 0.05
#: The weak weekday must trail the other days by at least this much to be worth saying.
MIN_RATE_GAP = 0.25
MIN_PER_WEEKDAY = 3


def _skipped_weekdays(frame: AnalysisFrame) -> list[Insight]:
    out = []
    for goal in frame.habits():
        if goal.status not in OPEN_STATUSES or goal.cadence == Cadence.MONTHLY:
            continue
        col = frame.done[goal.id].dropna()
        col = col[col.index < pd.Timestamp(frame.today)]  # today isn't over yet
        if len(col) < MIN_DAYS or col.nunique() < 2:
            continue
        wd = pd.DatetimeIndex(col.index).weekday
        done = np.array([col[wd == d].sum() for d in range(7)])
        total = np.array([(wd == d).sum() for d in range(7)])
        if (total == 0).any():
            continue
        table = np.column_stack([done, total - done])
        if (table.sum(axis=0) == 0).any():
            continue
        _, p, _, _ = chi2_contingency(table)
        rates = done / total
        worst = int(np.argmin(rates))
        others = (done.sum() - done[worst]) / (total.sum() - total[worst])
        if p >= P_MAX or others - rates[worst] < MIN_RATE_GAP:
            continue
        out.append(
            Insight(
                id=f"weekday:{goal.id}:skip",
                kind=InsightKind.WEEKDAY,
                severity=Severity.WARNING,
                title=f"You tend to skip {goal.title} on {DAYS[worst]}s",
                detail=(
                    f"{goal.title} happens on {pct(rates[worst])} of {DAYS[worst]}s vs "
                    f"{pct(others)} of other days. Planning it ahead on {DAYS[worst]}s could help."
                ),
                goal_ids=(goal.id,),
                evidence={
                    "n": int(total.sum()),
                    "p": round(float(p), 4),
                    "weekday": DAYS[worst],
                    "worst_rate": round(float(rates[worst]), 2),
                    "other_rate": round(float(others), 2),
                    "test": "chi-square",
                },
                chart={
                    "type": "weekday",
                    "labels": SHORT,
                    "values": [round(float(r), 2) for r in rates],
                },
            )
        )
    return out


def _productive_weekday(frame: AnalysisFrame) -> list[Insight]:
    s = frame.checkins["productivity"].dropna()
    if len(s) < MIN_DAYS or s.nunique() < 2:
        return []
    weekdays = pd.DatetimeIndex(s.index).weekday
    groups = [s[weekdays == d].to_numpy() for d in range(7)]
    if any(len(g) < MIN_PER_WEEKDAY for g in groups):
        return []
    _, p = kruskal(*groups)
    if p >= P_MAX:
        return []
    means = [float(g.mean()) for g in groups]
    best = int(np.argmax(means))
    others = float(np.concatenate([g for i, g in enumerate(groups) if i != best]).mean())
    return [
        Insight(
            id="weekday:global:productivity",
            kind=InsightKind.WEEKDAY,
            severity=Severity.INFO,
            title=f"Your most productive day is {DAYS[best]}",
            detail=(
                f"Productivity averages {means[best]:.1f} on {DAYS[best]}s vs {others:.1f} on "
                "other days. Consider saving your hardest work for it."
            ),
            metric="productivity",
            evidence={
                "n": len(s),
                "p": round(float(p), 4),
                "weekday": DAYS[best],
                "test": "kruskal-wallis",
            },
            chart={"type": "weekday", "labels": SHORT, "values": [round(m, 2) for m in means]},
        )
    ]


def analyze(frame: AnalysisFrame) -> list[Insight]:
    return _skipped_weekdays(frame) + _productive_weekday(frame)
