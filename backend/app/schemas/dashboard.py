from datetime import date
from uuid import UUID

from pydantic import BaseModel

from app.models import Cadence, GoalKind
from app.schemas.common import OUT_CONFIG


class BestStreak(BaseModel):
    model_config = OUT_CONFIG

    goal_id: UUID
    title: str
    length: int
    unit: str


class Summary(BaseModel):
    model_config = OUT_CONFIG

    active_goals: int
    on_track_pct: float | None
    habit_rate: float | None
    #: Change vs. the previous window of the same length.
    habit_rate_delta: float | None
    checkin_streak: int
    entries_logged: int
    goals_completed: int
    best_streak: BestStreak | None


class ActivityDay(BaseModel):
    model_config = OUT_CONFIG

    date: date
    count: int
    value: float


class Period(BaseModel):
    model_config = OUT_CONFIG

    start: date
    end: date
    done: int
    met: bool
    partial: bool


class HabitPeriods(BaseModel):
    model_config = OUT_CONFIG

    goal_id: UUID
    title: str
    cadence: Cadence | None
    target: float
    periods: list[Period]


class CorrelationMatrix(BaseModel):
    model_config = OUT_CONFIG

    labels: list[str]
    matrix: list[list[float | None]]
    n: list[list[int]]


class CheckinPoint(BaseModel):
    model_config = OUT_CONFIG

    date: date
    mood: float | None
    energy: float | None
    stress: float | None
    productivity: float | None
    sleep_hours: float | None
    mood_avg: float | None
    energy_avg: float | None
    stress_avg: float | None
    productivity_avg: float | None
    sleep_hours_avg: float | None


class DashboardOut(BaseModel):
    model_config = OUT_CONFIG

    window_days: int
    summary: Summary
    activity: list[ActivityDay]
    habits: list[HabitPeriods]
    #: Monday..Sunday completion share across habits, or null without enough data.
    weekday: list[float | None] | None
    correlations: CorrelationMatrix
    checkins: list[CheckinPoint]


class BurnupPoint(BaseModel):
    model_config = OUT_CONFIG

    date: date
    actual: float | None
    ideal: float | None


class BurnupOut(BaseModel):
    model_config = OUT_CONFIG

    goal_id: UUID
    kind: GoalKind
    unit: str | None
    target: float
    deadline: date | None
    points: list[BurnupPoint]
