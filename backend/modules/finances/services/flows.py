"""The finance graph: what each item is worth in a window, and who funds what.

All maths is Decimal in the user's base currency. Items without an exchange rate are left out
and reported as warnings instead of being silently counted as zero.
"""

import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, Protocol

from modules.finances.models import (
    FinCategory,
    FinItem,
    FinLink,
    FinOccurrenceMark,
    Frequency,
    ItemKind,
    MarkStatus,
)
from modules.finances.services.allocation import allocate
from modules.finances.services.recurrence import monthly_equivalent, occurrences

CENT = Decimal("0.01")
ZERO = Decimal(0)
MISSING_GOAL_LABEL = "Removed goal"

NodeType = Literal["income", "expense", "category", "goal", "asset", "liability"]
EdgeType = Literal["funds", "categorized", "caused_by", "generates"]


class Converter(Protocol):
    def convert(self, amount: Decimal, source: str, target: str, on: date) -> Decimal | None: ...


@dataclass
class Node:
    id: str
    type: NodeType
    label: str
    value: Decimal
    frequency: Frequency | None = None
    goal_missing: bool | None = None
    over_allocated: bool = False
    #: Category colour (a group colour name); None for other nodes.
    color: str | None = None


@dataclass(frozen=True)
class AssetInfo:
    name: str
    liability: bool


@dataclass(frozen=True)
class Edge:
    source: str
    target: str
    type: EdgeType
    value: Decimal | None = None


@dataclass(frozen=True)
class Totals:
    income: Decimal
    expense: Decimal
    net: Decimal
    unallocated: Decimal
    unfunded: Decimal
    over_committed: list[str]


@dataclass(frozen=True)
class GraphWarning:
    item_id: str
    code: Literal["no_rate"]


@dataclass
class FinanceGraph:
    nodes: list[Node]
    edges: list[Edge]
    totals: Totals
    warnings: list[GraphWarning] = field(default_factory=list)
    range: tuple[date, date] | None = None


@dataclass(frozen=True)
class _Shown:
    item: FinItem
    value: Decimal
    #: (day the amount is converted on, amount in the item's currency) per counted occurrence.
    occurrences: list[tuple[date, Decimal]]


def _not_ended(item: FinItem, today: date) -> bool:
    """Part of the regular budget: running now or starting later, but not finished."""
    return item.end_date is None or item.end_date >= today


def _occurrences(
    item: FinItem,
    span: tuple[date, date] | None,
    today: date,
    marks: Mapping[tuple[uuid.UUID, date], FinOccurrenceMark],
) -> list[tuple[date, Decimal]]:
    if span is None:
        recurring = item.frequency != Frequency.ONCE and _not_ended(item, today)
        return [(today, item.amount)] if recurring else []
    out = []
    for day in occurrences(item.frequency, item.start_date, item.end_date, *span):
        mark = marks.get((item.id, day))
        if mark is not None and mark.status == MarkStatus.SKIPPED:
            continue
        out.append((day, mark.actual_amount if mark and mark.actual_amount else item.amount))
    return out


def _per_window(amount: Decimal, item: FinItem, span: tuple[date, date] | None) -> Decimal:
    """A converted per-occurrence amount as the window counts it (monthly in "regular")."""
    return monthly_equivalent(amount, item.frequency) if span is None else amount


def build_graph(
    *,
    items: Sequence[FinItem],
    categories: Mapping[uuid.UUID, Sequence[FinCategory]],
    links: Sequence[FinLink],
    marks: Mapping[tuple[uuid.UUID, date], FinOccurrenceMark],
    span: tuple[date, date] | None,
    today: date,
    converter: Converter,
    base: str,
    goal_titles: Mapping[uuid.UUID, str],
    assets: Mapping[uuid.UUID, AssetInfo] | None = None,
) -> FinanceGraph:
    """Flows only. An asset node is sized by what its items bring in or cost in the window;
    what the asset itself is worth is never part of any node value or total."""
    assets = assets or {}
    warnings: list[GraphWarning] = []
    shown: dict[uuid.UUID, _Shown] = {}
    for item in items:
        if item.archived_at is not None:
            continue
        occs = _occurrences(item, span, today, marks)
        converted = [converter.convert(a, item.currency, base, d) for d, a in occs]
        if any(c is None for c in converted):
            warnings.append(GraphWarning(str(item.id), "no_rate"))
            continue
        value = sum((_per_window(c, item, span) for c in converted if c is not None), ZERO)
        if value > 0:
            shown[item.id] = _Shown(item, value, occs)

    nodes: dict[str, Node] = {}
    edges: list[Edge] = []
    ordered = sorted(shown.values(), key=lambda s: (s.item.kind != ItemKind.INCOME, s.item.title))
    for s in ordered:
        nodes[str(s.item.id)] = Node(
            str(s.item.id), s.item.kind.value, s.item.title, s.value, s.item.frequency
        )

    funded_in: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    funded_out: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    into: dict[uuid.UUID, list[FinLink]] = defaultdict(list)
    for lk in links:
        income, expense = shown.get(lk.income_id), shown.get(lk.expense_id)
        if income and expense and income.item.kind == ItemKind.INCOME:
            into[lk.expense_id].append(lk)
    for expense_id, expense_links in into.items():
        expense = shown[expense_id]
        per_link: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
        for day, amount in expense.occurrences:
            shares = [allocate(amount, lk.share_pct, lk.amount) for lk in expense_links]
            total = sum(shares, ZERO)
            if total > amount:
                nodes[str(expense_id)].over_allocated = True
                shares = [(s * amount / total).quantize(CENT, ROUND_HALF_UP) for s in shares]
            for lk, share in zip(expense_links, shares, strict=True):
                share_base = converter.convert(share, expense.item.currency, base, day)
                per_link[lk.id] += _per_window(share_base or ZERO, expense.item, span)
        for lk in expense_links:
            value = per_link[lk.id]
            funded_in[expense_id] += value
            funded_out[lk.income_id] += value
            edges.append(Edge(str(lk.income_id), str(expense_id), "funds", value))

    for s in ordered:
        for category in categories.get(s.item.id, []):
            key = f"category:{category.id}"
            node = nodes.setdefault(
                key, Node(key, "category", category.name, ZERO, color=category.color)
            )
            node.value += s.value
            edges.append(Edge(str(s.item.id), key, "categorized"))
        if s.item.goal_id is not None:
            key = f"goal:{s.item.goal_id}"
            title = goal_titles.get(s.item.goal_id)
            node = nodes.setdefault(
                key,
                Node(key, "goal", title or MISSING_GOAL_LABEL, ZERO, goal_missing=title is None),
            )
            node.value += s.value
            edges.append(Edge(str(s.item.id), key, "caused_by"))
        asset = assets.get(s.item.asset_id) if s.item.asset_id else None
        if asset is not None:
            key = f"asset:{s.item.asset_id}"
            kind: NodeType = "liability" if asset.liability else "asset"
            node = nodes.setdefault(key, Node(key, kind, asset.name, ZERO))
            node.value += s.value
            edges.append(Edge(key, str(s.item.id), "generates"))

    incomes = [s for s in ordered if s.item.kind == ItemKind.INCOME]
    expenses = [s for s in ordered if s.item.kind == ItemKind.EXPENSE]
    income_total = sum((s.value for s in incomes), ZERO)
    expense_total = sum((s.value for s in expenses), ZERO)
    totals = Totals(
        income=income_total,
        expense=expense_total,
        net=income_total - expense_total,
        unallocated=sum((max(ZERO, s.value - funded_out[s.item.id]) for s in incomes), ZERO),
        unfunded=sum((max(ZERO, s.value - funded_in[s.item.id]) for s in expenses), ZERO),
        over_committed=[str(s.item.id) for s in incomes if funded_out[s.item.id] > s.value],
    )
    return FinanceGraph(list(nodes.values()), edges, totals, warnings, span)
