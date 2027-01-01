from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

AreaId = Literal["health", "learning", "career", "mind", "creative"]
HHMM = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class TemplateOut(BaseModel):
    id: str
    area: AreaId
    title: str
    summary: str
    goal_count: int
    habit_count: int


class OnboardingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    areas: list[AreaId] = Field(min_length=1, max_length=3)
    templates: list[Annotated[str, StringConstraints(max_length=64)]] = Field(max_length=5)
    sample_data: bool = False
    checkin_time: HHMM | None = None
    email_reminder: bool = False


class FirstLogOut(BaseModel):
    id: UUID
    title: str
    kind: str
    unit: str | None


class OnboardingOut(BaseModel):
    created_goal_ids: list[UUID]
    #: Habits and targets to log on day one (at most three).
    first_log: list[FirstLogOut]


class DemoOut(BaseModel):
    active: bool
