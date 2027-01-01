import math
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models import Cadence, GoalKind, GoalStatus
from app.services import dashboard
from tests.unit.frames import TODAY, days_back, habit, make_frame, target


def days(n: int) -> timedelta:
    return timedelta(days=n)


class TestSummary:
    def test_counts_and_rates(self) -> None:
        on_pace = target(
            "On pace",
            {d: 1 for d in days_back(10)},
            target_value=20,
            start=TODAY - days(9),
            deadline=TODAY + days(10),
        )
        behind = target(
            "Behind", {}, target_value=20, start=TODAY - days(9), deadline=TODAY + days(10)
        )
        daily = habit("Read", days_back(14))  # 2 complete weeks fully met
        paused = target(
            "Paused", {}, target_value=5, start=TODAY - days(5), status=GoalStatus.PAUSED
        )
        s = dashboard.summary(make_frame([on_pace, behind, daily, paused], days=30))
        assert s["active_goals"] == 3
        assert s["on_track_pct"] == 0.5
        assert s["habit_rate"] == 1.0
        assert s["entries_logged"] == 10 + 14
        assert s["best_streak"] == {
            "goal_id": daily.meta.id,
            "title": "Read",
            "length": 14,
            "unit": "day",
        }

    def test_habit_rate_delta_compares_with_the_previous_window(self) -> None:
        # Previous 14 days: every other day; this window: every day.
        done = [d for d in days_back(28) if d > TODAY - days(14) or d.toordinal() % 2 == 0]
        s = dashboard.summary(make_frame([habit("Read", done, start=TODAY - days(27))], days=14))
        assert s["habit_rate"] == 1.0
        assert s["habit_rate_delta"] == pytest.approx(0.5, abs=0.1)

    def test_checkin_streak_tolerates_today_not_done_yet(self) -> None:
        checkins = {d: {"mood": 3} for d in days_back(6) if d != TODAY}
        checkins[TODAY - days(9)] = {"mood": 3}
        assert dashboard.summary(make_frame(checkins=checkins))["checkin_streak"] == 5

    def test_goals_completed_in_window(self) -> None:
        from dataclasses import replace

        done = target(
            "Done", {}, target_value=1, start=TODAY - days(40), status=GoalStatus.COMPLETED
        )
        done.meta = replace(done.meta, completed_on=TODAY - days(3))
        old = target("Old", {}, target_value=1, start=TODAY - days(90), status=GoalStatus.COMPLETED)
        old.meta = replace(old.meta, completed_on=TODAY - days(60))
        assert dashboard.summary(make_frame([done, old], days=30))["goals_completed"] == 1

    def test_empty(self) -> None:
        s = dashboard.summary(make_frame())
        assert s == {
            "active_goals": 0,
            "on_track_pct": None,
            "habit_rate": None,
            "habit_rate_delta": None,
            "checkin_streak": 0,
            "entries_logged": 0,
            "goals_completed": 0,
            "best_streak": None,
        }


def test_activity_counts_goals_touched_and_output() -> None:
    day = TODAY - days(1)
    apps = target("Apply", {day: 2}, target_value=10, start=TODAY - days(20))
    run = habit("Run", [day, TODAY - days(2)])
    rows = {r["date"]: r for r in dashboard.activity(make_frame([apps, run], days=7))}
    assert rows[day] == {"date": day, "count": 2, "value": 0.2}
    assert rows[TODAY] == {"date": TODAY, "count": 0, "value": 0.0}
    assert len(rows) == 7


def test_habit_periods_for_charts() -> None:
    gym = habit(
        "Gym",
        [d for d in days_back(21) if d.weekday() < 3],
        cadence=Cadence.WEEKLY,
        target=3,
        start=TODAY - days(20),
    )
    [series] = dashboard.habit_periods(make_frame([gym], days=28))
    assert series["title"] == "Gym"
    assert series["cadence"] == Cadence.WEEKLY
    assert [p["met"] for p in series["periods"][-3:]] == [True, True, True]
    assert series["periods"][-1]["partial"] is False  # current week already met


def test_weekday_profile() -> None:
    read = habit("Read", [d for d in days_back(56) if d.weekday() != 4])
    profile = dashboard.weekday_profile(make_frame([read]), read.meta.id)
    assert profile is not None
    assert profile[4] == 0
    assert profile[0] == 1
    assert dashboard.weekday_profile(make_frame([read])) == profile  # one habit: same average


def test_weekday_profile_needs_data() -> None:
    assert dashboard.weekday_profile(make_frame()) is None


def test_checkin_series_has_rolling_means() -> None:
    checkins = {d: {"mood": 2 if i < 3 else 5} for i, d in enumerate(days_back(6))}
    rows = dashboard.checkin_series(make_frame(checkins=checkins, days=6))
    assert len(rows) == 6
    assert rows[0]["mood_avg"] is None  # fewer than 3 points so far
    assert rows[2]["mood_avg"] == pytest.approx(2.0)
    assert rows[5]["mood_avg"] == pytest.approx(3.5)
    assert rows[5]["energy"] is None


class TestBurnup:
    def test_target(self) -> None:
        start = TODAY - days(4)
        points = dashboard.burnup(
            kind=GoalKind.TARGET,
            start=start,
            deadline=TODAY + days(5),
            target=Decimal(10),
            entries=[(start, Decimal(2)), (TODAY - days(1), Decimal(3))],
            step_dates=[],
            steps_total=0,
            today=TODAY,
        )
        assert points[0] == {"date": start, "actual": 2.0, "ideal": 0.0}
        assert points[4] == {"date": TODAY, "actual": 5.0, "ideal": pytest.approx(4.444, abs=0.01)}
        assert points[-1] == {"date": TODAY + days(5), "actual": None, "ideal": 10.0}

    def test_milestone_counts_steps(self) -> None:
        start = TODAY - days(2)
        points = dashboard.burnup(
            kind=GoalKind.MILESTONE,
            start=start,
            deadline=None,
            target=None,
            entries=[],
            step_dates=[TODAY - days(1)],
            steps_total=4,
            today=TODAY,
        )
        assert [p["actual"] for p in points] == [0.0, 1.0, 1.0]
        assert all(p["ideal"] is None for p in points)

    def test_long_history_is_thinned(self) -> None:
        start = TODAY - days(900)
        points = dashboard.burnup(
            kind=GoalKind.TARGET,
            start=start,
            deadline=None,
            target=Decimal(100),
            entries=[],
            step_dates=[],
            steps_total=0,
            today=TODAY,
        )
        assert len(points) <= 400
        assert points[-1]["date"] == TODAY


def test_no_nan_leaks_into_payloads() -> None:
    frame = make_frame([habit("Run", [TODAY - days(3)])], checkins={TODAY: {"mood": 4}}, days=14)
    payload = [dashboard.summary(frame), dashboard.activity(frame), dashboard.checkin_series(frame)]

    def walk(x: object) -> None:
        if isinstance(x, float):
            assert not math.isnan(x)
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(payload)
    assert date  # noqa
