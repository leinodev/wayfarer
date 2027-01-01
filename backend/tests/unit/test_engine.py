import uuid
from typing import Any

import pytest

from app.services.insights import engine
from app.services.insights.types import Insight, InsightKind, Severity
from tests.unit.frames import make_frame

GOAL = uuid.uuid4()


def fake(
    kind: InsightKind,
    severity: Severity,
    key: str,
    goal: uuid.UUID | None = None,
    effect: float = 0,
) -> Insight:
    return Insight(
        id=f"{kind}:{goal or 'global'}:{key}",
        kind=kind,
        severity=severity,
        title=key,
        detail=key,
        goal_ids=(goal,) if goal else (),
        evidence={"effect": effect},
    )


@pytest.fixture
def analyzers(monkeypatch: pytest.MonkeyPatch) -> Any:
    def install(*fns: Any) -> None:
        monkeypatch.setattr(engine, "ANALYZERS", [(f.__name__, f) for f in fns])

    return install


def test_orders_by_severity_then_kind_then_strength(analyzers: Any) -> None:
    def a(_: Any) -> list[Insight]:
        return [
            fake(InsightKind.DRIVER, Severity.POSITIVE, "weak", effect=0.2),
            fake(InsightKind.DRIVER, Severity.POSITIVE, "strong", effect=-0.9),
            fake(InsightKind.GAP, Severity.CRITICAL, "gap"),
            fake(InsightKind.WEEKDAY, Severity.INFO, "weekday"),
            fake(InsightKind.FORECAST, Severity.WARNING, "forecast"),
        ]

    analyzers(a)
    assert [i.title for i in engine.generate_insights(make_frame())] == [
        "gap",
        "forecast",
        "strong",
        "weak",
        "weekday",
    ]


def test_a_failing_analyzer_does_not_break_the_rest(
    analyzers: Any, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(_: Any) -> list[Insight]:
        raise ValueError("boom")

    def ok(_: Any) -> list[Insight]:
        return [fake(InsightKind.GAP, Severity.INFO, "ok")]

    analyzers(broken, ok)
    assert [i.title for i in engine.generate_insights(make_frame())] == ["ok"]
    assert "analyzer_failed" in caplog.text


def test_dedupes_and_filters_by_goal(analyzers: Any) -> None:
    other = uuid.uuid4()

    def a(_: Any) -> list[Insight]:
        return [
            fake(InsightKind.GAP, Severity.INFO, "mine", GOAL),
            fake(InsightKind.GAP, Severity.INFO, "mine", GOAL),
            fake(InsightKind.GAP, Severity.INFO, "theirs", other),
        ]

    analyzers(a)
    assert [i.title for i in engine.generate_insights(make_frame())] == ["mine", "theirs"]
    assert [i.title for i in engine.generate_insights(make_frame(), goal_id=GOAL)] == ["mine"]


def test_real_analyzers_handle_an_empty_frame() -> None:
    assert engine.generate_insights(make_frame()) == []


def test_a_year_of_heavy_use_is_fast() -> None:
    import time

    import numpy as np

    from tests.unit.frames import days_back, habit

    rng = np.random.default_rng(0)
    days = days_back(365)
    seeds = [habit(f"Habit {i}", [d for d in days if rng.random() < 0.6]) for i in range(30)]
    checkins = {
        d: {
            "mood": int(rng.integers(1, 6)),
            "productivity": int(rng.integers(1, 6)),
            "sleep_hours": float(rng.uniform(5, 9)),
        }
        for d in days
    }
    frame = make_frame(seeds, checkins, days=365)
    # Coverage tracing slows Python several-fold; keep the guard meaningful in both modes.
    import sys

    budget = 6.0 if "coverage" in sys.modules else 2.0
    started = time.perf_counter()
    engine.generate_insights(frame)
    assert time.perf_counter() - started < budget
