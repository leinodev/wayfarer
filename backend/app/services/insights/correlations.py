"""What goes together, and what drives how your days feel.

Every candidate pair is tested (same day and next day), then the p-values are corrected
together with Benjamini-Hochberg so that testing many pairs doesn't manufacture findings.
A pair is reported only with enough data, a meaningful effect size AND q < 0.10.
These are associations, never proven causes; the UI says so.
"""

import math
import uuid
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
from scipy.stats import false_discovery_control, fisher_exact, mannwhitneyu, spearmanr

from app.services.insights.frame import AnalysisFrame
from app.services.insights.types import Insight, InsightKind, Severity, pct

MIN_N = 14
MIN_GROUP = 5
#: Targets/milestones need this many active days to be tested as a driver.
MIN_ACTIVE_DAYS = 10
Q_MAX = 0.10
#: Effect-size floors: below these a "significant" result isn't worth anyone's attention.
MIN_RATING_DIFF = 0.4
MIN_OUTPUT_DIFF_SD = 0.25
MIN_RANK_BISERIAL = 0.2
MIN_PROB_DIFF = 0.15
MIN_RHO = 0.3
MAX_INSIGHTS = 8
MATRIX_SIZE = 12

RATINGS = ("mood", "energy", "stress", "productivity")
METRIC_LABEL = {
    "mood": "mood",
    "energy": "energy",
    "stress": "stress",
    "productivity": "productivity",
    "sleep_hours": "sleep",
}


@dataclass(frozen=True)
class Variable:
    key: str
    label: str
    series: pd.Series
    binary: bool
    goal_id: uuid.UUID | None = None
    metric: str | None = None


@dataclass(frozen=True)
class Candidate:
    driver: Variable
    outcome: Variable
    lag: int
    n: int
    p: float
    effect: float
    strength: float
    floor_ok: bool
    test: str
    extra: dict[str, float]


def variables(frame: AnalysisFrame) -> list[Variable]:
    out = [
        Variable(f"habit:{g.id}", g.title, frame.done[g.id], True, goal_id=g.id)
        for g in frame.habits()
    ]
    for g in frame.non_habits():
        col = frame.activity.get(g.id)
        if col is not None and (col == 1).sum() >= MIN_ACTIVE_DAYS:
            out.append(Variable(f"activity:{g.id}", g.title, col, True, goal_id=g.id))
    for metric, label in METRIC_LABEL.items():
        col = frame.checkins[metric]
        if col.notna().sum() >= MIN_N:
            out.append(Variable(f"checkin:{metric}", label, col, False, metric=metric))
    if (frame.output > 0).sum() >= MIN_ACTIVE_DAYS:
        out.append(
            Variable("output", "progress on your goals", frame.output, False, metric="output")
        )
    return out


def _test(driver: Variable, outcome: Variable, lag: int) -> Candidate | None:
    pair = pd.concat([driver.series, outcome.series.shift(-lag)], axis=1).dropna()
    n = len(pair)
    if n < MIN_N:
        return None
    a, b = pair.iloc[:, 0], pair.iloc[:, 1]
    if a.nunique() < 2 or b.nunique() < 2:
        return None

    if driver.binary and not outcome.binary:
        with_, without = b[a == 1], b[a == 0]
        if len(with_) < MIN_GROUP or len(without) < MIN_GROUP:
            return None
        u, p = mannwhitneyu(with_, without, alternative="two-sided")
        effect = float(with_.mean() - without.mean())
        rbc = 2 * float(u) / (len(with_) * len(without)) - 1
        floor = (
            MIN_RATING_DIFF if outcome.metric in RATINGS else MIN_OUTPUT_DIFF_SD * float(b.std())
        )
        return Candidate(
            driver,
            outcome,
            lag,
            n,
            float(p),
            effect,
            abs(rbc),
            abs(effect) >= floor and abs(rbc) >= MIN_RANK_BISERIAL,
            "mann-whitney",
            {"mean_with": float(with_.mean()), "mean_without": float(without.mean())},
        )

    if driver.binary and outcome.binary:
        table = np.array(
            [
                [((a == 1) & (b == 1)).sum(), ((a == 1) & (b == 0)).sum()],
                [((a == 0) & (b == 1)).sum(), ((a == 0) & (b == 0)).sum()],
            ]
        )
        if (table.sum(axis=1) < MIN_GROUP).any():
            return None
        _, p = fisher_exact(table)
        p_with = table[0, 0] / table[0].sum()
        p_without = table[1, 0] / table[1].sum()
        effect = float(p_with - p_without)
        return Candidate(
            driver,
            outcome,
            lag,
            n,
            float(p),
            effect,
            abs(effect),
            abs(effect) >= MIN_PROB_DIFF,
            "fisher-exact",
            {"p_with": float(p_with), "p_without": float(p_without)},
        )

    rho, p = spearmanr(a, b)
    return Candidate(
        driver,
        outcome,
        lag,
        n,
        float(p),
        float(rho),
        abs(float(rho)),
        abs(float(rho)) >= MIN_RHO,
        "spearman",
        {},
    )


def _candidates(frame: AnalysisFrame) -> list[Candidate]:
    vs = variables(frame)
    drivers = [v for v in vs if v.binary or v.metric == "sleep_hours"]
    outcomes = [v for v in vs if v.binary or v.metric in RATINGS or v.metric == "output"]
    found = []
    for driver in drivers:
        for outcome in outcomes:
            if driver.key == outcome.key or (driver.goal_id and driver.goal_id == outcome.goal_id):
                continue
            if not driver.binary and outcome.binary:
                continue  # sleep -> "did a habit" is out of scope
            if driver.binary and outcome.binary and driver.key > outcome.key:
                continue  # binary pairs are symmetric at lag 0; test each pair once per lag
            target = outcome
            if outcome.key == "output" and driver.goal_id in frame.output_parts:
                own = frame.output_parts[driver.goal_id]
                target = replace(outcome, series=outcome.series - own)
            for lag in (0, 1):
                candidate = _test(driver, target, lag)
                if candidate is not None:
                    found.append(candidate)
    return found


def _describe(c: Candidate) -> tuple[InsightKind, Severity, str, str]:
    d, o = c.driver.label, c.outcome.label
    when = "The day after" if c.lag else "On days"
    if c.outcome.binary:
        ratio = c.extra["p_with"] / c.extra["p_without"] if c.extra["p_without"] else float("inf")
        likely = f"{ratio:.1f}× as likely" if math.isfinite(ratio) else "much more likely"
        next_day = " the next day" if c.lag else ""
        return (
            InsightKind.CORRELATION,
            Severity.INFO,
            f"{d} and {o} tend to go together"
            if c.effect > 0
            else f"{d} and {o} rarely go together",
            f"After logging {d} you log {o}{next_day} {pct(c.extra['p_with'])} of the time vs "
            f"{pct(c.extra['p_without'])} otherwise ({likely}).",
        )
    beneficial = (c.effect < 0) if c.outcome.metric == "stress" else (c.effect > 0)
    severity = Severity.POSITIVE if beneficial else Severity.WARNING
    direction = "higher" if c.effect > 0 else "lower"
    if not c.driver.binary:
        title = f"More sleep goes with {direction} {o}" + (" the next day" if c.lag else "")
        detail = (
            f"Across {c.n} days, sleep and {'next-day ' if c.lag else ''}{o} move together "
            f"(ρ = {c.effect:.2f})."
        )
        return InsightKind.DRIVER, severity, title, detail
    with_, without = c.extra["mean_with"], c.extra["mean_without"]
    fmt = "{:.2f}" if c.outcome.metric == "output" else "{:.1f}"
    title = f"{d} {'is followed by' if c.lag else 'comes with'} {direction} {o}" + (
        " the next day" if c.lag else ""
    )
    detail = (
        f"{when} you log {d}, your {o} averages {fmt.format(with_)} vs {fmt.format(without)} "
        f"({c.effect:+.1f}){' the next day' if c.lag else ''}."
    )
    return InsightKind.DRIVER, severity, title, detail


def analyze(frame: AnalysisFrame) -> list[Insight]:
    candidates = _candidates(frame)
    if not candidates:
        return []
    qs = false_discovery_control([c.p for c in candidates], method="bh")
    kept: dict[tuple[str, str], tuple[Candidate, float]] = {}
    for c, q in zip(candidates, qs, strict=True):
        if q >= Q_MAX or not c.floor_ok:
            continue
        score = c.strength * -math.log10(max(float(q), 1e-12))
        key = (c.driver.key, c.outcome.key)
        if key not in kept or score > kept[key][0].strength * -math.log10(max(kept[key][1], 1e-12)):
            kept[key] = (c, float(q))  # keep the stronger lag for each pair

    ranked = sorted(
        kept.values(), key=lambda cq: cq[0].strength * -math.log10(max(cq[1], 1e-12)), reverse=True
    )
    out = []
    for c, q in ranked[:MAX_INSIGHTS]:
        kind, severity, title, detail = _describe(c)
        goal_ids = tuple(g for g in (c.driver.goal_id, c.outcome.goal_id) if g)
        out.append(
            Insight(
                id=f"{kind}:{c.driver.key}:{c.outcome.key}:{c.lag}",
                kind=kind,
                severity=severity,
                title=title,
                detail=detail,
                goal_ids=goal_ids,
                metric=c.outcome.metric
                if c.outcome.metric in METRIC_LABEL or c.outcome.metric == "output"
                else None,
                evidence={
                    "n": c.n,
                    "effect": round(c.effect, 3),
                    "p": round(c.p, 5),
                    "q": round(q, 5),
                    "lag": c.lag,
                    "test": c.test,
                    "driver": c.driver.key,
                    "outcome": c.outcome.key,
                    **{k: round(v, 3) for k, v in c.extra.items()},
                },
            )
        )
    return out


def correlation_matrix(
    frame: AnalysisFrame,
) -> tuple[list[str], list[list[float | None]], list[list[int]]]:
    """Descriptive Spearman matrix for the dashboard (no significance filtering)."""
    vs = sorted(variables(frame), key=lambda v: int(v.series.notna().sum()), reverse=True)[
        :MATRIX_SIZE
    ]
    if not vs:
        return [], [], []
    labels = [v.label.capitalize() if v.metric else v.label for v in vs]
    data = pd.DataFrame({i: v.series for i, v in enumerate(vs)})
    present = data.notna().astype(int)
    counts = present.T @ present
    usable = [c for c in data.columns if data[c].nunique() >= 2]
    rho = (
        data[usable].corr(method="spearman", min_periods=MIN_N)
        if usable
        else pd.DataFrame(dtype=float)
    ).reindex(index=data.columns, columns=data.columns)
    rho_arr = rho.to_numpy(dtype=float)
    n_arr = counts.to_numpy(dtype=int)
    matrix = [[None if math.isnan(v) else round(float(v), 3) for v in row] for row in rho_arr]
    return labels, matrix, [[int(v) for v in row] for row in n_arr]
