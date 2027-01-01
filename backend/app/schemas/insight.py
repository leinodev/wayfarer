from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel

from app.schemas.common import OUT_CONFIG
from app.services.insights.types import Insight, InsightKind

SeverityLabel = Literal["info", "positive", "warning", "critical"]
WINDOWS = (30, 90, 180, 365)


def _supported_window(days: int) -> int:
    if days not in WINDOWS:
        raise ValueError("Use a window of 30, 90, 180 or 365 days")
    return days


# An int (not a Literal) so "?days=90" from the query string is coerced, then checked.
WindowDays = Annotated[int, AfterValidator(_supported_window)]


class InsightOut(BaseModel):
    model_config = OUT_CONFIG

    id: str
    kind: InsightKind
    severity: int
    severity_label: SeverityLabel
    title: str
    detail: str
    goal_ids: list[UUID]
    metric: str | None
    evidence: dict[str, Any]
    chart: dict[str, Any] | None

    @classmethod
    def from_insight(cls, insight: Insight) -> "InsightOut":
        return cls(
            id=insight.id,
            kind=insight.kind,
            severity=int(insight.severity),
            severity_label=insight.severity.name.lower(),
            title=insight.title,
            detail=insight.detail,
            goal_ids=list(insight.goal_ids),
            metric=insight.metric,
            evidence=insight.evidence,
            chart=insight.chart,
        )


class InsightsOut(BaseModel):
    model_config = OUT_CONFIG

    window_days: int
    #: Days in the window with at least one logged entry.
    logged_days: int
    checkin_days: int
    insights: list[InsightOut]
    #: Set when the plan shortened the window (Free: 30 days); the data itself is kept.
    history_limit_days: int | None = None
    #: Analyzers that need more history, with when they unlock.
    locked: list["LockedInsightOut"] = []


class LockedInsightOut(BaseModel):
    model_config = OUT_CONFIG

    kind: str
    title: str
    reason: str
    needed: int
    have: int
    unlocks_in_days: int
