import warnings
from datetime import date, timedelta

import numpy as np
import pytest

from app.services.insights import correlations
from app.services.insights.types import InsightKind, Severity
from tests.unit.frames import days_back, habit, make_frame

DAYS = days_back(90)


def rating(x: float) -> int:
    return int(min(5, max(1, round(x))))


def planted(effect: float, *, lag: int = 0, seed: int = 42, metric: str = "productivity"):  # type: ignore[no-untyped-def]
    rng = np.random.default_rng(seed)
    done = {d for d in DAYS if rng.random() < 0.5}
    checkins = {}
    for d in DAYS:
        cause = d - timedelta(days=lag)
        boost = effect if cause in done else 0.0
        checkins[d] = {metric: rating(3 + boost + rng.normal(0, 0.8))}
    return habit("Workout", sorted(done)), checkins


def drivers(insights):  # type: ignore[no-untyped-def]
    return [i for i in insights if i.kind == InsightKind.DRIVER]


def test_detects_a_same_day_driver() -> None:
    seed, checkins = planted(1.0)
    found = drivers(correlations.analyze(make_frame([seed], checkins)))
    hit = [i for i in found if i.metric == "productivity" and i.evidence["lag"] == 0]
    assert len(hit) == 1
    assert hit[0].severity == Severity.POSITIVE
    assert hit[0].evidence["q"] < 0.10
    assert 0.6 < hit[0].evidence["effect"] < 1.4
    assert "Workout" in hit[0].title


def test_detects_a_next_day_effect() -> None:
    seed, checkins = planted(1.2, lag=1)
    found = drivers(correlations.analyze(make_frame([seed], checkins)))
    lags = {i.evidence["lag"] for i in found if i.metric == "productivity"}
    assert 1 in lags
    assert "next day" in next(i for i in found if i.evidence["lag"] == 1).detail


def test_lower_stress_is_a_good_thing() -> None:
    seed, checkins = planted(-1.2, metric="stress")
    found = drivers(correlations.analyze(make_frame([seed], checkins)))
    stress = [i for i in found if i.metric == "stress" and i.evidence["lag"] == 0]
    assert stress and stress[0].severity == Severity.POSITIVE


def test_sleep_and_mood() -> None:
    rng = np.random.default_rng(5)
    checkins = {}
    for d in DAYS:
        sleep = float(rng.uniform(5, 9))
        checkins[d] = {
            "sleep_hours": round(sleep, 1),
            "mood": rating(sleep - 4 + rng.normal(0, 0.5)),
        }
    found = drivers(correlations.analyze(make_frame(checkins=checkins)))
    assert any(i.evidence["driver"] == "checkin:sleep_hours" and i.metric == "mood" for i in found)


def test_habits_that_travel_together() -> None:
    rng = np.random.default_rng(9)
    workout = {d for d in DAYS if rng.random() < 0.5}
    reading = {d for d in DAYS if rng.random() < (0.85 if d in workout else 0.2)}
    seeds = [habit("Workout", sorted(workout)), habit("Reading", sorted(reading))]
    found = [
        i for i in correlations.analyze(make_frame(seeds)) if i.kind == InsightKind.CORRELATION
    ]
    assert found
    assert found[0].severity == Severity.INFO


def test_noise_stays_quiet_after_fdr() -> None:
    rng = np.random.default_rng(11)
    seeds = [habit(f"Noise {i}", sorted(d for d in DAYS if rng.random() < 0.5)) for i in range(30)]
    checkins = {d: {"productivity": int(rng.integers(1, 6))} for d in DAYS}
    assert len(correlations.analyze(make_frame(seeds, checkins))) <= 1


def test_constant_series_are_skipped_without_warnings() -> None:
    checkins = {
        d: {"productivity": 3, "mood": int(np.random.default_rng(1).integers(1, 6))} for d in DAYS
    }
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        found = correlations.analyze(make_frame([habit("Always", DAYS)], checkins))
    assert found == []


def test_too_few_overlapping_days() -> None:
    seed, checkins = planted(1.5)
    short = dict(list(checkins.items())[-10:])
    assert correlations.analyze(make_frame([seed], short)) == []


def test_correlation_matrix() -> None:
    seed, checkins = planted(1.0)
    labels, rho, n = correlations.correlation_matrix(make_frame([seed], checkins))
    assert "Workout" in labels and "Productivity" in labels
    i, j = labels.index("Workout"), labels.index("Productivity")
    assert rho[i][j] == pytest.approx(rho[j][i])
    assert rho[i][j] > 0.3
    assert n[i][j] >= 80
    assert rho[i][i] == pytest.approx(1.0)
    assert date  # imported for type clarity


def test_a_goal_is_not_credited_for_its_own_output() -> None:
    # Regression (browser QA): a target's activity was "driving" overall output that it
    # alone produced. Its own contribution must be removed before testing.
    from tests.unit.frames import target

    rng = np.random.default_rng(4)
    entries = {d: 1.0 for d in DAYS if rng.random() < 0.5}
    goal = target("Apply", entries, target_value=30, start=DAYS[0])
    found = correlations.analyze(make_frame([goal]))
    assert not [i for i in found if i.evidence.get("outcome") == "output"]
