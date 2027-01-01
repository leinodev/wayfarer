from datetime import date, timedelta

from app.models import Cadence, GoalStatus
from app.services.insights import gaps
from app.services.insights.types import InsightKind, Severity
from tests.unit.frames import TODAY, days_back, habit, make_frame


def daily_except(hole: set[date], n: int = 120) -> list[date]:
    return [d for d in days_back(n) if d not in hole]


def by_kind(insights, kind):  # type: ignore[no-untyped-def]
    return [i for i in insights if i.kind == kind]


def test_longest_gap_in_window_is_reported() -> None:
    hole = {TODAY - timedelta(days=20 + i) for i in range(9)}  # 9 missed days ending 20 days ago
    found = by_kind(
        gaps.analyze(make_frame([habit("Workout", daily_except(hole))])), InsightKind.GAP
    )
    longest = [i for i in found if i.id.endswith(":longest")]
    assert len(longest) == 1
    assert longest[0].severity == Severity.INFO
    assert "9 days" in longest[0].title
    assert longest[0].evidence["length"] == 9


def test_current_gap_warns() -> None:
    done = [d for d in days_back(60) if d <= TODAY - timedelta(days=4)]  # nothing for 3 full days
    found = gaps.analyze(make_frame([habit("Reading", done)]))
    current = [i for i in found if i.id.endswith(":current")]
    assert len(current) == 1
    assert "3 days" in current[0].title
    assert current[0].severity >= Severity.WARNING


def test_unusually_long_current_gap_is_critical() -> None:
    done = [
        d for d in days_back(90) if d <= TODAY - timedelta(days=8)
    ]  # 7-day current gap, usually none
    current = [
        i for i in gaps.analyze(make_frame([habit("Reading", done)])) if i.id.endswith(":current")
    ]
    assert current[0].severity == Severity.CRITICAL


def test_streak_and_personal_best() -> None:
    hole = {TODAY - timedelta(days=30)}
    found = by_kind(
        gaps.analyze(make_frame([habit("Meditate", daily_except(hole, 60))])), InsightKind.STREAK
    )
    assert len(found) == 1
    assert found[0].severity == Severity.POSITIVE
    assert "30-day streak" in found[0].title
    assert "personal best" in found[0].detail


def test_weekly_gaps_are_counted_in_weeks() -> None:
    # 4x/week target; met every week except the last two complete weeks.
    met_weeks = [d for d in days_back(84) if d < date(2026, 9, 28) and d.weekday() < 4]
    found = gaps.analyze(make_frame([habit("Gym", met_weeks, cadence=Cadence.WEEKLY, target=4)]))
    current = [i for i in found if i.id.endswith(":current")]
    assert "2 weeks" in current[0].title


def test_paused_habits_have_no_current_gap() -> None:
    done = [d for d in days_back(60) if d <= TODAY - timedelta(days=10)]
    seed = habit("Paused", done, status=GoalStatus.PAUSED)
    assert not [i for i in gaps.analyze(make_frame([seed])) if i.id.endswith(":current")]


def test_needs_some_history() -> None:
    assert gaps.analyze(make_frame([habit("New", days_back(2))])) == []


def test_insights_carry_a_small_chart() -> None:
    hole = {TODAY - timedelta(days=5 + i) for i in range(4)}
    found = gaps.analyze(make_frame([habit("Workout", daily_except(hole, 40))]))
    assert all(i.chart and len(i.chart["values"]) <= 12 for i in found)
