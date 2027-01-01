from datetime import date
from uuid import UUID

from pydantic import BaseModel

from app.schemas.checkin import CheckinOut
from app.schemas.common import OUT_CONFIG
from app.schemas.goal import GoalOut
from app.schemas.group import GroupColor
from app.services.prioritization import State, Tone


class ReasonOut(BaseModel):
    model_config = OUT_CONFIG

    text: str
    tone: Tone


class GroupBrief(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    name: str
    color: GroupColor


class StepBrief(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    title: str


class TodayItem(BaseModel):
    model_config = OUT_CONFIG

    goal: GoalOut
    group: GroupBrief
    score: float
    state: State
    reasons: list[ReasonOut]
    #: Value already logged today, if any (for quick-action buttons).
    logged_today: float | None
    #: First unfinished checklist step, for one-tap completion.
    next_step: StepBrief | None


class TodaySummary(BaseModel):
    model_config = OUT_CONFIG

    urgent: int
    habits_due: int
    habits_done: int


class TodayOut(BaseModel):
    model_config = OUT_CONFIG

    date: date
    checkin: CheckinOut | None
    items: list[TodayItem]
    summary: TodaySummary
