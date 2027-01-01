"""Insights that need history say when they unlock, and why."""

from app.services.insights.locked import locked_insights


def test_a_new_account_sees_every_history_analyzer_locked() -> None:
    locked = {i.kind: i for i in locked_insights(checkin_days=0, logged_days=0, checkin_weeks=0)}
    assert set(locked) == {"correlation", "weekday", "trend"}
    assert locked["correlation"].unlocks_in_days == 14
    assert locked["correlation"].needed == 14
    assert locked["correlation"].have == 0
    assert "14 check-ins" in locked["correlation"].reason
    assert locked["weekday"].unlocks_in_days == 28
    assert locked["trend"].unlocks_in_days == 42


def test_counts_down_as_history_grows() -> None:
    locked = {i.kind: i for i in locked_insights(checkin_days=9, logged_days=20, checkin_weeks=2)}
    assert locked["correlation"].unlocks_in_days == 5
    assert locked["weekday"].unlocks_in_days == 8
    assert locked["trend"].unlocks_in_days == 28


def test_nothing_is_locked_once_there_is_enough() -> None:
    assert locked_insights(checkin_days=30, logged_days=60, checkin_weeks=8) == []
