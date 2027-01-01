import datetime as dt
from uuid import UUID

from pydantic import BaseModel

from app.models import Cadence, GoalKind, GoalStatus
from app.schemas.common import OUT_CONFIG


class CalendarGoalOut(BaseModel):
    """A goal placed on the calendar. `span_*` is the stretch it occupies; an active goal past its
    deadline also has an overdue tail of `overdue_days` after `span_end`."""

    model_config = OUT_CONFIG

    id: UUID
    title: str
    group_id: UUID
    parent_goal_id: UUID | None
    kind: GoalKind
    status: GoalStatus
    priority: int
    tags: list[str]
    start_date: dt.date
    deadline: dt.date | None
    completed_on: dt.date | None
    span_start: dt.date
    span_end: dt.date
    open_ended: bool
    overdue_days: int
    progress: float
    expected_progress: float | None
    pace_gap: float | None
    progress_label: str
    unit: str | None
    cadence: Cadence | None
    cadence_target: float | None


class ArtefactCreatedOut(BaseModel):
    """An artefact written that day (the user's local date), for the day view's "Notes written"."""

    model_config = OUT_CONFIG

    date: dt.date
    artefact_id: UUID
    title: str
    goal_id: UUID | None


class ActivityOut(BaseModel):
    model_config = OUT_CONFIG

    date: dt.date
    goal_id: UUID
    value: float


class HabitPeriodOut(BaseModel):
    """One cadence period of a habit; `done` counts the whole period."""

    model_config = OUT_CONFIG

    goal_id: UUID
    start: dt.date
    end: dt.date
    target: int
    done: int
    met: bool


class CalendarOut(BaseModel):
    model_config = OUT_CONFIG

    range_from: dt.date
    range_to: dt.date
    today: dt.date
    goals: list[CalendarGoalOut]
    activity: list[ActivityOut]
    habit_periods: list[HabitPeriodOut]
    checkin_dates: list[dt.date]
    artefacts_created: list[ArtefactCreatedOut] = []
