from datetime import date
from decimal import Decimal

import pytest

from app.models import Cadence
from app.services.habits import done_days_in_period, period_bounds


@pytest.mark.parametrize(
    ("cadence", "day", "expected"),
    [
        (Cadence.DAILY, date(2026, 10, 14), (date(2026, 10, 14), date(2026, 10, 14))),
        # 2026-10-12 is a Monday; ISO weeks run Monday..Sunday
        (Cadence.WEEKLY, date(2026, 10, 12), (date(2026, 10, 12), date(2026, 10, 18))),
        (Cadence.WEEKLY, date(2026, 10, 18), (date(2026, 10, 12), date(2026, 10, 18))),
        (Cadence.WEEKLY, date(2026, 10, 19), (date(2026, 10, 19), date(2026, 10, 25))),
        (Cadence.WEEKLY, date(2026, 12, 31), (date(2026, 12, 28), date(2027, 1, 3))),
        (Cadence.MONTHLY, date(2026, 2, 14), (date(2026, 2, 1), date(2026, 2, 28))),
        (Cadence.MONTHLY, date(2028, 2, 29), (date(2028, 2, 1), date(2028, 2, 29))),
        (Cadence.MONTHLY, date(2026, 12, 31), (date(2026, 12, 1), date(2026, 12, 31))),
    ],
)
def test_period_bounds(cadence: Cadence, day: date, expected: tuple[date, date]) -> None:
    assert period_bounds(cadence, day) == expected


def test_done_days_counts_only_qualifying_entries_inside_the_window() -> None:
    entries = [
        (date(2026, 10, 11), Decimal(30)),  # previous week
        (date(2026, 10, 12), Decimal(30)),
        (date(2026, 10, 13), Decimal(10)),  # below minimum
        (date(2026, 10, 14), Decimal(0)),
        (date(2026, 10, 15), Decimal(45)),
    ]
    assert (
        done_days_in_period(
            entries, date(2026, 10, 12), date(2026, 10, 18), min_daily_value=Decimal(20)
        )
        == 2
    )
    assert done_days_in_period(entries, date(2026, 10, 12), date(2026, 10, 18)) == 3


class TestCurrentStreak:
    TODAY = date(2026, 10, 14)  # Wednesday

    def entries(self, *days: int) -> list[tuple[date, Decimal]]:
        from datetime import timedelta

        return [(self.TODAY - timedelta(days=d), Decimal(1)) for d in days]

    def streak(
        self,
        cadence: Cadence,
        target: int,
        entries: list[tuple[date, Decimal]],
        start: date = date(2026, 1, 1),
    ) -> int:
        from app.services.habits import current_streak

        return current_streak(cadence, Decimal(target), entries, self.TODAY, start)

    def test_unfinished_current_week_does_not_break_the_streak(self) -> None:
        assert self.streak(Cadence.WEEKLY, 2, self.entries(3, 4, 10, 11)) == 2

    def test_finished_current_week_extends_it(self) -> None:
        assert self.streak(Cadence.WEEKLY, 2, self.entries(0, 1, 3, 4, 10, 11)) == 3

    def test_a_missed_week_breaks_it(self) -> None:
        assert self.streak(Cadence.WEEKLY, 2, self.entries(3, 4, 17, 18)) == 1

    def test_daily(self) -> None:
        assert self.streak(Cadence.DAILY, 1, self.entries(0, 1, 2, 3, 5)) == 4
        assert self.streak(Cadence.DAILY, 1, self.entries(1, 2, 3)) == 3  # today not done yet

    def test_never_counts_before_the_goal_started(self) -> None:
        start = date(2026, 10, 12)
        assert self.streak(Cadence.DAILY, 1, self.entries(0, 1, 2, 3, 4, 5), start=start) == 3

    def test_no_entries(self) -> None:
        assert self.streak(Cadence.MONTHLY, 4, []) == 0


class TestPeriodSeries:
    TODAY = date(2026, 10, 14)  # Wednesday

    def series(
        self, entries: list[date], start: date, cadence: Cadence = Cadence.WEEKLY, target: int = 2
    ):  # type: ignore[no-untyped-def]
        from app.services.habits import period_series

        return period_series(
            cadence, Decimal(target), [(d, Decimal(1)) for d in entries], start, self.TODAY
        )

    def test_weekly_periods_with_partial_edges(self) -> None:
        # Goal starts Wed 23 Sep: that first week (Mon 21) is truncated.
        periods = self.series(
            [date(2026, 9, 24), date(2026, 10, 1), date(2026, 10, 2), date(2026, 10, 13)],
            start=date(2026, 9, 23),
        )
        assert [(p.start, p.done, p.met, p.partial) for p in periods] == [
            (date(2026, 9, 21), 1, False, True),  # truncated, not met → partial
            (date(2026, 9, 28), 2, True, False),
            (date(2026, 10, 5), 0, False, False),
            (date(2026, 10, 12), 1, False, True),  # current, not met yet → partial
        ]

    def test_met_edges_are_not_partial(self) -> None:
        periods = self.series([date(2026, 10, 12), date(2026, 10, 13)], start=date(2026, 10, 12))
        assert [(p.met, p.partial) for p in periods] == [(True, False)]

    def test_daily(self) -> None:
        periods = self.series(
            [date(2026, 10, 12)], start=date(2026, 10, 12), cadence=Cadence.DAILY, target=1
        )
        assert [(p.start, p.met, p.partial) for p in periods] == [
            (date(2026, 10, 12), True, False),
            (date(2026, 10, 13), False, False),
            (date(2026, 10, 14), False, True),
        ]


def test_longest_streak_and_completion_rate() -> None:
    from app.services.habits import PeriodStat, completion_rate, longest_streak

    def p(met: bool, partial: bool = False) -> PeriodStat:
        return PeriodStat(date(2026, 1, 1), date(2026, 1, 1), 0, met, partial)

    periods = [p(True), p(True), p(False), p(True), p(True), p(True), p(False, partial=True)]
    assert longest_streak(periods) == 3
    assert completion_rate(periods) == pytest.approx(5 / 6)
    assert completion_rate([p(False, partial=True)]) is None
