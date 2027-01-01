"""Build synthetic AnalysisFrames for analyzer tests (no database)."""

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from app.models import Cadence, GoalKind, GoalStatus
from app.services.insights.frame import AnalysisFrame, CheckinRow, GoalMeta, frame_from

TODAY = date(2026, 10, 14)  # Wednesday


@dataclass
class Seed:
    meta: GoalMeta
    entries: dict[date, float] = field(default_factory=dict)
    step_dates: list[date] = field(default_factory=list)


def days_back(n: int, today: date = TODAY) -> list[date]:
    """The last n days, oldest first, ending today."""
    return [today - timedelta(days=i) for i in range(n - 1, -1, -1)]


def habit(
    title: str,
    done: Iterable[date],
    *,
    cadence: Cadence = Cadence.DAILY,
    target: int = 1,
    start: date | None = None,
    value: float = 1.0,
    min_daily: float | None = None,
    status: GoalStatus = GoalStatus.ACTIVE,
    priority: int = 3,
) -> Seed:
    done = list(done)
    meta = GoalMeta(
        id=uuid.uuid4(),
        title=title,
        kind=GoalKind.HABIT,
        status=status,
        priority=priority,
        start_date=start or (min(done) if done else TODAY - timedelta(days=200)),
        cadence=cadence,
        cadence_target=Decimal(target),
        min_daily_value=Decimal(str(min_daily)) if min_daily is not None else None,
    )
    return Seed(meta, {d: value for d in done})


def target(
    title: str,
    entries: Mapping[date, float],
    *,
    target_value: float,
    start: date,
    deadline: date | None = None,
    priority: int = 3,
    status: GoalStatus = GoalStatus.ACTIVE,
    unit: str | None = None,
) -> Seed:
    meta = GoalMeta(
        id=uuid.uuid4(),
        title=title,
        kind=GoalKind.TARGET,
        status=status,
        priority=priority,
        start_date=start,
        deadline=deadline,
        target_value=Decimal(str(target_value)),
        unit=unit,
    )
    return Seed(meta, dict(entries))


def milestone(
    title: str,
    *,
    steps_total: int,
    step_dates: list[date],
    start: date,
    deadline: date | None = None,
    priority: int = 3,
) -> Seed:
    meta = GoalMeta(
        id=uuid.uuid4(),
        title=title,
        kind=GoalKind.MILESTONE,
        status=GoalStatus.ACTIVE,
        priority=priority,
        start_date=start,
        deadline=deadline,
        steps_total=steps_total,
    )
    return Seed(meta, step_dates=list(step_dates))


def make_frame(
    seeds: Iterable[Seed] = (),
    checkins: Mapping[date, Mapping[str, float]] | None = None,
    *,
    today: date = TODAY,
    days: int = 90,
) -> AnalysisFrame:
    seeds = list(seeds)
    rows = [
        CheckinRow(day=d, **{k: float(v) for k, v in metrics.items()})
        for d, metrics in (checkins or {}).items()
    ]
    return frame_from(
        goals=[s.meta for s in seeds],
        entries={
            s.meta.id: [(d, Decimal(str(v))) for d, v in sorted(s.entries.items())] for s in seeds
        },
        step_dates={s.meta.id: sorted(s.step_dates) for s in seeds},
        checkins=rows,
        today=today,
        days=days,
    )
