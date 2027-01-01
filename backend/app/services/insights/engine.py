import logging
import time
import uuid
from collections.abc import Callable

from app.services.insights import correlations, forecast, gaps, neglect, trend, weekday
from app.services.insights.frame import AnalysisFrame
from app.services.insights.types import KIND_ORDER, Insight

logger = logging.getLogger(__name__)

Analyzer = Callable[[AnalysisFrame], list[Insight]]

ANALYZERS: list[tuple[str, Analyzer]] = [
    ("gaps", gaps.analyze),
    ("forecast", forecast.analyze),
    ("neglect", neglect.analyze),
    ("trend", trend.analyze),
    ("weekday", weekday.analyze),
    ("correlations", correlations.analyze),
]


def _rank(insight: Insight) -> tuple[int, int, float]:
    effect = insight.evidence.get("effect", 0) or 0
    return (-insight.severity, KIND_ORDER.index(insight.kind), -abs(float(effect)))


def generate_insights(frame: AnalysisFrame, goal_id: uuid.UUID | None = None) -> list[Insight]:
    """Run every analyzer; one failing analyzer never takes the others down."""
    started = time.perf_counter()
    found: dict[str, Insight] = {}
    for name, analyze in ANALYZERS:
        try:
            for insight in analyze(frame):
                found.setdefault(insight.id, insight)
        except Exception:
            logger.exception("analyzer_failed", extra={"analyzer": name})
    insights = [i for i in found.values() if goal_id is None or goal_id in i.goal_ids]
    insights.sort(key=_rank)
    logger.info(
        "insights_generated",
        extra={"n": len(insights), "ms": round((time.perf_counter() - started) * 1000, 1)},
    )
    return insights
