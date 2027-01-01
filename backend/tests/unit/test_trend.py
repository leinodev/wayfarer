from datetime import date

from app.services.insights import trend
from app.services.insights.types import Severity
from tests.unit.frames import TODAY, days_back, habit, make_frame


def weeks_ago(d: date) -> int:
    return (TODAY - d).days // 7


def test_improving_habit() -> None:
    # Week k (0 = this week) has max(1, 7 - k // 2) of 7 days done: steadily rising.
    done = [d for d in days_back(84) if d.weekday() < max(1, 7 - weeks_ago(d) // 2)]
    found = trend.analyze(make_frame([habit("Stretch", done)]))
    assert [i.severity for i in found] == [Severity.POSITIVE]
    assert "trending up" in found[0].title


def test_declining_habit() -> None:
    done = [d for d in days_back(84) if d.weekday() < min(7, 1 + weeks_ago(d) // 2)]
    found = trend.analyze(make_frame([habit("Stretch", done)]))
    assert [i.severity for i in found] == [Severity.WARNING]
    assert "slipping" in found[0].title


def test_flat_habit_is_quiet() -> None:
    done = [d for d in days_back(84) if d.weekday() < 4]
    assert trend.analyze(make_frame([habit("Steady", done)])) == []


def test_mood_rising_and_stress_rising() -> None:
    checkins = {
        d: {
            "mood": min(5, 1 + (84 - (TODAY - d).days) // 20),
            "stress": min(5, 1 + (84 - (TODAY - d).days) // 20),
        }
        for d in days_back(84)
    }
    found = {i.metric: i for i in trend.analyze(make_frame(checkins=checkins))}
    assert found["mood"].severity == Severity.POSITIVE
    assert found["stress"].severity == Severity.WARNING


def test_needs_six_weeks() -> None:
    done = [d for d in days_back(30) if d.weekday() < min(7, 1 + weeks_ago(d) * 2)]
    assert trend.analyze(make_frame([habit("Short", done)])) == []
