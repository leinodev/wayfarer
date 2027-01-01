from datetime import timedelta

from app.services.insights import forecast
from app.services.insights.types import Severity
from tests.unit.frames import TODAY, days_back, habit, make_frame, milestone, target


def days(n: int) -> timedelta:
    return timedelta(days=n)


def test_behind_schedule_warns_with_required_rate() -> None:
    goal = target(
        "Apply",
        {d: 1 for d in days_back(14)},
        target_value=30,
        start=TODAY - days(13),
        deadline=TODAY + days(10),
        unit="applications",
    )
    found = forecast.analyze(make_frame([goal]))
    assert len(found) == 1
    assert found[0].severity == Severity.WARNING
    assert "Need 1.6/day" in found[0].detail
    assert found[0].evidence["rate"] == 1


def test_close_deadline_is_critical() -> None:
    goal = target(
        "Apply",
        {d: 1 for d in days_back(14)},
        target_value=30,
        start=TODAY - days(13),
        deadline=TODAY + days(5),
    )
    assert forecast.analyze(make_frame([goal]))[0].severity == Severity.CRITICAL


def test_on_track_is_positive() -> None:
    goal = target(
        "Apply",
        {d: 2 for d in days_back(10)},
        target_value=40,
        start=TODAY - days(9),
        deadline=TODAY + days(12),
    )
    found = forecast.analyze(make_frame([goal]))
    assert found[0].severity == Severity.POSITIVE


def test_stalled_goal_is_critical() -> None:
    goal = target(
        "Apply",
        {TODAY - days(20): 3},
        target_value=30,
        start=TODAY - days(25),
        deadline=TODAY + days(30),
    )
    found = forecast.analyze(make_frame([goal]))
    assert found[0].severity == Severity.CRITICAL
    assert "No progress" in found[0].title


def test_overdue_is_critical() -> None:
    goal = target(
        "Apply",
        {TODAY - days(3): 3},
        target_value=30,
        start=TODAY - days(40),
        deadline=TODAY - days(2),
    )
    found = forecast.analyze(make_frame([goal]))
    assert found[0].severity == Severity.CRITICAL
    assert "overdue" in found[0].title


def test_milestone_pace() -> None:
    visa = milestone(
        "Visa",
        steps_total=5,
        step_dates=[TODAY - days(15)],
        start=TODAY - days(30),
        deadline=TODAY + days(3),
    )
    found = forecast.analyze(make_frame([visa]))
    assert found[0].severity >= Severity.WARNING
    assert "4 steps" in found[0].detail


def test_ignores_habits_and_open_ended_targets() -> None:
    seeds = [habit("Run", days_back(10)), target("Read", {}, target_value=5, start=TODAY)]
    assert forecast.analyze(make_frame(seeds)) == []
