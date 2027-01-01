"""The finance graph: node values per window, funding allocation, totals and warnings."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from modules.finances.models import (
    FinCategory,
    FinItem,
    FinLink,
    FinOccurrenceMark,
    Frequency,
    ItemKind,
    MarkStatus,
)
from modules.finances.services.flows import FinanceGraph, build_graph
from modules.finances.services.recurrence import Window, window_range

TODAY = date(2026, 6, 30)  # a Tuesday


class FakeFx:
    """EUR -> quote rates that never change; missing quotes have no rate."""

    def __init__(self, **rates: str) -> None:
        self.rates = {"EUR": Decimal(1)} | {q: Decimal(r) for q, r in rates.items()}

    def convert(self, amount: Decimal, source: str, target: str, on: date) -> Decimal | None:
        if source == target:
            return amount
        if source not in self.rates or target not in self.rates:
            return None
        return (amount / self.rates[source] * self.rates[target]).quantize(Decimal("0.01"))


def item(**kw: Any) -> FinItem:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        "kind": ItemKind.EXPENSE,
        "title": "Item",
        "amount": Decimal("100"),
        "currency": "EUR",
        "frequency": Frequency.MONTHLY,
        "start_date": date(2026, 1, 1),
        "end_date": None,
        "goal_id": None,
        "archived_at": None,
    }
    return FinItem(**(defaults | kw))


def income(**kw: Any) -> FinItem:
    return item(kind=ItemKind.INCOME, **kw)


def link(src: FinItem, dst: FinItem, **kw: Any) -> FinLink:
    return FinLink(id=uuid.uuid4(), income_id=src.id, expense_id=dst.id, **kw)


def graph(
    items: list[FinItem],
    window: Window = "regular",
    links: list[FinLink] | None = None,
    marks: list[FinOccurrenceMark] | None = None,
    categories: dict[uuid.UUID, list[FinCategory]] | None = None,
    goals: dict[uuid.UUID, str] | None = None,
    fx: FakeFx | None = None,
) -> FinanceGraph:
    return build_graph(
        items=items,
        categories=categories or {},
        links=links or [],
        marks={(m.item_id, m.occurs_on): m for m in marks or []},
        span=window_range(window, TODAY),
        today=TODAY,
        converter=fx or FakeFx(),
        base="EUR",
        goal_titles=goals or {},
    )


def values(g: FinanceGraph) -> dict[str, Decimal]:
    return {n.id: n.value for n in g.nodes}


def test_regular_shows_monthly_equivalents_of_recurring_items_not_yet_ended() -> None:
    rent = item(amount=Decimal("1200"), frequency=Frequency.QUARTERLY)
    weekly = item(amount=Decimal("12"), frequency=Frequency.WEEKLY)
    once = item(frequency=Frequency.ONCE, start_date=TODAY)
    ended = item(end_date=date(2026, 3, 1))
    archived = item(archived_at=date(2026, 1, 1))
    # Starts later: part of the regular budget already (the user's decision, 2026-12-10).
    future = item(amount=Decimal("30"), frequency=Frequency.MONTHLY, start_date=date(2026, 8, 1))
    g = graph([rent, weekly, once, ended, future, archived])
    assert values(g) == {
        str(rent.id): Decimal("400.00"),
        str(weekly.id): Decimal("52.00"),
        str(future.id): Decimal("30.00"),
    }
    assert g.totals.expense == Decimal("482.00")


def test_regular_keeps_items_ending_today_and_drops_one_time_future_items() -> None:
    last_day = item(amount=Decimal("10"), frequency=Frequency.MONTHLY, end_date=TODAY)
    future_once = item(amount=Decimal("99"), frequency=Frequency.ONCE, start_date=date(2026, 9, 1))
    g = graph([last_day, future_once])
    assert values(g) == {str(last_day.id): Decimal("10.00")}


def test_windows_sum_occurrences_with_marks() -> None:
    weekly = item(amount=Decimal("10"), frequency=Frequency.WEEKLY, start_date=date(2026, 6, 1))
    once = item(amount=Decimal("50"), frequency=Frequency.ONCE, start_date=date(2026, 6, 20))
    marks = [
        FinOccurrenceMark(
            item_id=weekly.id,
            occurs_on=date(2026, 6, 8),
            status=MarkStatus.PAID,
            actual_amount=Decimal("15"),
        ),
        FinOccurrenceMark(
            item_id=weekly.id,
            occurs_on=date(2026, 6, 15),
            status=MarkStatus.SKIPPED,
            actual_amount=None,
        ),
    ]
    g = graph([weekly, once], window="1m", marks=marks)
    # 1, 8 (15), 15 (skipped), 22, 29 June.
    assert values(g) == {str(weekly.id): Decimal("45"), str(once.id): Decimal("50")}
    assert g.range == (date(2026, 5, 31), TODAY)
    assert values(graph([weekly, once], window="today")) == {}


def test_funding_by_share_amount_and_full() -> None:
    salary = income(amount=Decimal("3000"))
    rent, phone, gym = item(amount=Decimal("900")), item(amount=Decimal("30")), item()
    links = [
        link(salary, rent, share_pct=Decimal("50")),
        link(salary, phone, amount=Decimal("40")),
        link(salary, gym),
    ]
    g = graph([salary, rent, phone, gym], links=links)
    funds = {e.target: e.value for e in g.edges if e.type == "funds"}
    assert funds == {
        str(rent.id): Decimal("450.00"),
        str(phone.id): Decimal("30.00"),
        str(gym.id): Decimal("100.00"),
    }
    assert g.totals.unallocated == Decimal("2420.00")
    assert g.totals.unfunded == Decimal("450.00")
    assert g.totals.net == Decimal("1970.00")
    assert g.totals.over_committed == []


def test_over_allocation_is_scaled_and_flagged() -> None:
    a, b = income(amount=Decimal("100")), income(amount=Decimal("100"))
    rent = item(amount=Decimal("100"))
    g = graph([a, b, rent], links=[link(a, rent), link(b, rent)])
    assert sorted(e.value for e in g.edges if e.type == "funds") == [Decimal(50), Decimal(50)]
    node = next(n for n in g.nodes if n.id == str(rent.id))
    assert node.over_allocated is True
    assert g.totals.unfunded == 0


def test_over_committed_incomes() -> None:
    small = income(amount=Decimal("100"))
    rent = item(amount=Decimal("300"))
    g = graph([small, rent], links=[link(small, rent)])
    assert g.totals.over_committed == [str(small.id)]
    assert g.totals.unallocated == 0


def test_mixed_currencies_and_missing_rates() -> None:
    usd = item(amount=Decimal("125"), currency="USD")
    jpy = item(amount=Decimal("1000"), currency="JPY")
    g = graph([usd, jpy], fx=FakeFx(USD="1.25"))
    assert values(g) == {str(usd.id): Decimal("100.00")}
    assert [(w.item_id, w.code) for w in g.warnings] == [(str(jpy.id), "no_rate")]


def test_category_and_goal_nodes() -> None:
    goal_id, gone_id = uuid.uuid4(), uuid.uuid4()
    home = FinCategory(id=uuid.uuid4(), name="Home", color="sky")
    rent = item(amount=Decimal("900"), goal_id=goal_id)
    fees = item(amount=Decimal("100"), goal_id=gone_id)
    unused = FinCategory(id=uuid.uuid4(), name="Unused", color="rose")
    g = graph(
        [rent, fees],
        categories={rent.id: [home], fees.id: [home]},
        goals={goal_id: "Own a flat"},
    )
    nodes = {n.id: n for n in g.nodes}
    cat = nodes[f"category:{home.id}"]
    assert (cat.label, cat.value) == ("Home", Decimal("1000.00"))
    assert cat.color == "sky"  # the network draws categories as coloured areas
    assert nodes[str(rent.id)].color is None
    assert f"category:{unused.id}" not in nodes
    assert nodes[f"goal:{goal_id}"].label == "Own a flat"
    assert nodes[f"goal:{gone_id}"].goal_missing is True
    kinds = sorted((e.source, e.type) for e in g.edges)
    assert (str(rent.id), "caused_by") in kinds and (str(fees.id), "categorized") in kinds
