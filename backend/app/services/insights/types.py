import uuid
from dataclasses import dataclass, field
from enum import IntEnum, StrEnum
from typing import Any


class InsightKind(StrEnum):
    GAP = "gap"
    STREAK = "streak"
    FORECAST = "forecast"
    NEGLECT = "neglect"
    TREND = "trend"
    WEEKDAY = "weekday"
    DRIVER = "driver"
    CORRELATION = "correlation"


#: Tie-break order within one severity: concrete, actionable kinds first.
KIND_ORDER = list(InsightKind)


class Severity(IntEnum):
    INFO = 1
    POSITIVE = 2
    WARNING = 3
    CRITICAL = 4


@dataclass(frozen=True)
class Insight:
    #: Deterministic, e.g. "gap:<goal id>:current"; stable across requests for UI keys.
    id: str
    kind: InsightKind
    severity: Severity
    title: str
    detail: str
    goal_ids: tuple[uuid.UUID, ...] = ()
    #: Check-in metric the insight is about, if any (mood, stress, ...).
    metric: str | None = None
    #: The numbers behind the claim: n, effect, p, q, rates... Always shown to the user.
    evidence: dict[str, Any] = field(default_factory=dict)
    #: Small inline chart: {"type": "bars"|"weekday"|"line", "labels": [...], "values": [...]}.
    chart: dict[str, Any] | None = None


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def pct(x: float) -> str:
    return f"{round(x * 100)}%"


def num(x: float) -> str:
    """Compact number: 1.0 -> '1', 1.55 -> '1.6'."""
    return f"{round(x, 1):g}"
