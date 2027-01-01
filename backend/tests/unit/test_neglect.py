from datetime import timedelta

from app.models import GoalStatus
from app.services.insights import neglect
from app.services.insights.types import Severity
from tests.unit.frames import TODAY, days_back, habit, make_frame, milestone, target


def days(n: int) -> timedelta:
    return timedelta(days=n)


def test_long_neglect_of_important_goal_is_critical() -> None:
    goal = target(
        "Apply", {TODAY - days(25): 1}, target_value=30, start=TODAY - days(60), priority=2
    )
    found = neglect.analyze(make_frame([goal]))
    assert [(i.severity, i.evidence["idle_days"]) for i in found] == [(Severity.CRITICAL, 25)]


def test_moderate_neglect_warns() -> None:
    goal = target("Read", {}, target_value=5, start=TODAY - days(12), priority=4)
    found = neglect.analyze(make_frame([goal]))
    assert [i.severity for i in found] == [Severity.WARNING]
    assert "12 days" in found[0].title


def test_recent_activity_and_steps_count() -> None:
    active = target("Apply", {TODAY - days(2): 1}, target_value=30, start=TODAY - days(60))
    stepped = milestone("Visa", steps_total=3, step_dates=[TODAY - days(1)], start=TODAY - days(60))
    assert neglect.analyze(make_frame([active, stepped])) == []


def test_ignores_habits_and_paused_goals() -> None:
    paused = target("Old", {}, target_value=5, start=TODAY - days(60), status=GoalStatus.PAUSED)
    lazy_habit = habit("Run", [TODAY - days(30)])
    assert neglect.analyze(make_frame([paused, lazy_habit])) == []
    assert days_back(1)  # helper sanity
