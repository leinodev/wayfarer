"""The single data structure every analyzer reads.

`frame_from` is pure (tests build frames from synthetic data); `build_frame` is the only
insights code that touches the database: three queries (goals, entries, check-ins).
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.dates import user_today
from app.models import Cadence, DailyCheckin, Goal, GoalGroup, GoalKind, GoalStatus, User
from app.repositories.goals import GoalRepo
from app.services.habits import Entry, counts_as_done

METRICS = ("mood", "energy", "stress", "productivity", "sleep_hours")


@dataclass(frozen=True)
class GoalMeta:
    id: uuid.UUID
    title: str
    kind: GoalKind
    status: GoalStatus
    priority: int
    start_date: date
    group_id: uuid.UUID | None = None
    deadline: date | None = None
    target_value: Decimal | None = None
    unit: str | None = None
    cadence: Cadence | None = None
    cadence_target: Decimal | None = None
    min_daily_value: Decimal | None = None
    steps_total: int = 0
    completed_on: date | None = None


@dataclass(frozen=True)
class CheckinRow:
    day: date
    mood: float | None = None
    energy: float | None = None
    stress: float | None = None
    productivity: float | None = None
    sleep_hours: float | None = None


@dataclass
class AnalysisFrame:
    today: date
    start: date
    dates: pd.DatetimeIndex
    goals: dict[uuid.UUID, GoalMeta]
    #: Full history (not only the window): forecasts and streaks look further back.
    entries: dict[uuid.UUID, list[Entry]]
    step_dates: dict[uuid.UUID, list[date]]
    #: Window x goal: logged value, 0 on active days without an entry, NaN outside the goal's span.
    values: pd.DataFrame
    #: Window x habit: 1.0 done, 0.0 not done, NaN outside the span.
    done: pd.DataFrame
    #: Window x target/milestone: 1.0 if any entry or step completion that day.
    activity: pd.DataFrame
    #: Window x METRICS; missing check-ins stay NaN (never imputed).
    checkins: pd.DataFrame
    #: Window: normalized progress made on targets and milestones per day.
    output: pd.Series
    #: Each target/milestone's own share of `output`, so it can be excluded when that goal
    #: is itself the thing being tested (otherwise a goal "drives" its own progress).
    output_parts: dict[uuid.UUID, pd.Series] = field(default_factory=dict)
    meta: dict[str, int] = field(default_factory=dict)

    def habits(self) -> list[GoalMeta]:
        return [g for g in self.goals.values() if g.kind == GoalKind.HABIT]

    def non_habits(self) -> list[GoalMeta]:
        return [g for g in self.goals.values() if g.kind != GoalKind.HABIT]

    def span(self, goal: GoalMeta) -> tuple[date, date]:
        """The part of the window in which the goal existed."""
        end = min(goal.completed_on or self.today, self.today)
        return max(goal.start_date, self.start), end


def frame_from(
    *,
    goals: Sequence[GoalMeta],
    entries: Mapping[uuid.UUID, Sequence[Entry]],
    step_dates: Mapping[uuid.UUID, Sequence[date]],
    checkins: Sequence[CheckinRow],
    today: date,
    days: int,
) -> AnalysisFrame:
    start = today - timedelta(days=days - 1)
    dates = pd.date_range(start, today, freq="D")
    goal_map = {g.id: g for g in goals}
    frame = AnalysisFrame(
        today=today,
        start=start,
        dates=dates,
        goals=goal_map,
        entries={g.id: list(entries.get(g.id, [])) for g in goals},
        step_dates={g.id: list(step_dates.get(g.id, [])) for g in goals},
        values=pd.DataFrame(index=dates),
        done=pd.DataFrame(index=dates),
        activity=pd.DataFrame(index=dates),
        checkins=pd.DataFrame(index=dates, columns=list(METRICS), dtype=float),
        output=pd.Series(0.0, index=dates),
    )

    values, done, activity = {}, {}, {}
    output = pd.Series(0.0, index=dates)
    days_list = [start + timedelta(days=i) for i in range(days)]
    nan = float("nan")
    output_by_day: dict[date, float] = dict.fromkeys(days_list, 0.0)
    parts: dict[uuid.UUID, dict[date, float]] = {}
    for goal in goals:
        first, last = frame.span(goal)
        logged = {d: float(v) for d, v in entries.get(goal.id, []) if first <= d <= last}
        steps_on = {d for d in step_dates.get(goal.id, []) if first <= d <= last}
        inside = [first <= d <= last for d in days_list]
        col = pd.Series(
            [logged.get(d, 0.0) if ok else nan for d, ok in zip(days_list, inside, strict=True)],
            index=dates,
        )
        values[goal.id] = col

        if goal.kind == GoalKind.HABIT:
            done[goal.id] = pd.Series(
                [
                    float(counts_as_done(Decimal(str(logged.get(d, 0))), goal.min_daily_value))
                    if ok
                    else nan
                    for d, ok in zip(days_list, inside, strict=True)
                ],
                index=dates,
            )
            continue

        activity[goal.id] = pd.Series(
            [
                float(logged.get(d, 0) > 0 or d in steps_on) if ok else nan
                for d, ok in zip(days_list, inside, strict=True)
            ],
            index=dates,
        )
        share = parts.setdefault(goal.id, {})
        if goal.kind == GoalKind.TARGET and goal.target_value:
            for d, v in logged.items():
                share[d] = share.get(d, 0.0) + v / float(goal.target_value)
        elif goal.kind == GoalKind.MILESTONE and goal.steps_total:
            for d in step_dates.get(goal.id, []):
                if d in output_by_day:
                    share[d] = share.get(d, 0.0) + 1.0 / goal.steps_total
        for d, v in share.items():
            output_by_day[d] += v
    output = pd.Series([output_by_day[d] for d in days_list], index=dates)
    output_parts = {
        gid: pd.Series([share.get(d, 0.0) for d in days_list], index=dates)
        for gid, share in parts.items()
    }

    frame.values = pd.DataFrame(values, index=dates)
    frame.done = pd.DataFrame(done, index=dates)
    frame.activity = pd.DataFrame(activity, index=dates)
    frame.output = output
    frame.output_parts = output_parts

    rows = [r for r in checkins if start <= r.day <= today]
    by_day = {r.day: r for r in rows}
    frame.checkins = pd.DataFrame(
        {
            metric: [
                nan
                if (r := by_day.get(d)) is None or getattr(r, metric) is None
                else float(getattr(r, metric))
                for d in days_list
            ]
            for metric in METRICS
        },
        index=dates,
    )
    frame.meta = {
        "window_days": days,
        "checkin_days": len(rows),
        "logged_days": int((frame.values.fillna(0) > 0).any(axis=1).sum()) if values else 0,
    }
    return frame


def build_frame(
    db: Session, user: User, days: int, group_id: uuid.UUID | None = None
) -> AnalysisFrame:
    tz = ZoneInfo(user.timezone)
    stmt = (
        select(Goal)
        .join(GoalGroup, Goal.group_id == GoalGroup.id)
        .where(Goal.user_id == user.id, GoalGroup.archived_at.is_(None))
        .options(selectinload(Goal.steps))
    )
    if group_id is not None:
        stmt = stmt.where(Goal.group_id == group_id)
    goals = list(db.scalars(stmt))

    metas, step_dates = [], {}
    for g in goals:
        metas.append(
            GoalMeta(
                id=g.id,
                title=g.title,
                kind=g.kind,
                status=g.status,
                priority=g.priority,
                start_date=g.start_date,
                group_id=g.group_id,
                deadline=g.deadline,
                target_value=g.target_value,
                unit=g.unit,
                cadence=g.cadence,
                cadence_target=g.cadence_target,
                min_daily_value=g.min_daily_value,
                steps_total=len(g.steps),
                completed_on=g.completed_at.astimezone(tz).date() if g.completed_at else None,
            )
        )
        step_dates[g.id] = sorted(s.done_at.astimezone(tz).date() for s in g.steps if s.done_at)

    today = user_today(user.timezone)
    start = today - timedelta(days=days - 1)
    rows = db.scalars(
        select(DailyCheckin).where(
            DailyCheckin.user_id == user.id,
            DailyCheckin.checkin_date >= start,
            DailyCheckin.checkin_date <= today,
        )
    )
    checkins = [
        CheckinRow(
            day=c.checkin_date,
            mood=c.mood,
            energy=c.energy,
            stress=c.stress,
            productivity=c.productivity,
            sleep_hours=float(c.sleep_hours) if c.sleep_hours is not None else None,
        )
        for c in rows
    ]
    return frame_from(
        goals=metas,
        entries=GoalRepo(db, user.id).entries_by_goal([g.id for g in goals]),
        step_dates=step_dates,
        checkins=checkins,
        today=today,
        days=days,
    )
