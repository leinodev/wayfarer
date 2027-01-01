import numpy as np

from app.services.insights import weekday
from app.services.insights.types import Severity
from tests.unit.frames import days_back, habit, make_frame


def test_finds_a_skipped_weekday() -> None:
    rng = np.random.default_rng(1)
    done = [d for d in days_back(84) if d.weekday() != 4 and rng.random() < 0.8]
    found = weekday.analyze(make_frame([habit("Reading", done)]))
    assert len(found) == 1
    insight = found[0]
    assert insight.severity == Severity.WARNING
    assert "Fridays" in insight.title
    assert insight.evidence["p"] < 0.05
    assert insight.evidence["worst_rate"] == 0
    assert len(insight.chart["values"]) == 7  # type: ignore[index]


def test_no_pattern_in_noise() -> None:
    rng = np.random.default_rng(7)
    done = [d for d in days_back(84) if rng.random() < 0.5]
    assert weekday.analyze(make_frame([habit("Coin flip", done)])) == []


def test_every_day_is_not_a_pattern() -> None:
    assert weekday.analyze(make_frame([habit("Always", days_back(84))])) == []


def test_needs_four_weeks() -> None:
    done = [d for d in days_back(20) if d.weekday() != 4]
    assert weekday.analyze(make_frame([habit("New", done)])) == []


def test_most_productive_weekday() -> None:
    rng = np.random.default_rng(3)
    checkins = {
        d: {"productivity": 5 if d.weekday() == 1 else int(rng.integers(2, 4))}
        for d in days_back(84)
    }
    found = weekday.analyze(make_frame(checkins=checkins))
    assert len(found) == 1
    assert found[0].severity == Severity.INFO
    assert "Tuesday" in found[0].title
