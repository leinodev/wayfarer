from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, computed_field

from app.models import Cadence, Effort, GoalKind, GoalStatus
from app.schemas.common import OUT_CONFIG
from app.schemas.link import GoalRef, LinkOut
from app.schemas.progress import EntryOut

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
StepTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
Unit = Annotated[str, StringConstraints(strip_whitespace=True, max_length=32)]
Priority = Annotated[int, Field(ge=1, le=4)]
Amount = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Percent = Annotated[int, Field(ge=0, le=100)]
StatusComment = Annotated[str, StringConstraints(max_length=500)]

# Editable model attributes, in one place so create and update stay in sync.
GOAL_FIELDS = (
    "group_id", "title", "description", "why", "success_criteria", "kind", "priority", "effort",
    "unit", "target_value", "cadence", "cadence_target", "min_daily_value", "manual_progress",
    "start_date", "deadline", "parent_goal_id", "tags", "sort_order",
)  # fmt: skip


class GoalIn(BaseModel):
    group_id: UUID
    title: Title
    kind: GoalKind
    description: LongText | None = None
    why: LongText | None = None
    success_criteria: LongText | None = None
    priority: Priority = 3
    effort: Effort | None = None
    unit: Unit | None = None
    target_value: Amount | None = None
    cadence: Cadence | None = None
    cadence_target: Amount | None = None
    min_daily_value: Amount | None = None
    manual_progress: Percent | None = None
    start_date: date | None = None
    deadline: date | None = None
    parent_goal_id: UUID | None = None
    tags: list[str] = Field(default_factory=list, max_length=50)
    sort_order: int = 0
    steps: list[StepTitle] = Field(default_factory=list, max_length=50)


class GoalUpdate(BaseModel):
    group_id: UUID | None = None
    title: Title | None = None
    kind: GoalKind | None = None
    status: GoalStatus | None = None
    #: Why; required when blocking, cancelling or failing by hand.
    status_comment: StatusComment | None = None
    description: LongText | None = None
    why: LongText | None = None
    success_criteria: LongText | None = None
    priority: Priority | None = None
    effort: Effort | None = None
    unit: Unit | None = None
    target_value: Amount | None = None
    cadence: Cadence | None = None
    cadence_target: Amount | None = None
    min_daily_value: Amount | None = None
    manual_progress: Percent | None = None
    start_date: date | None = None
    deadline: date | None = None
    parent_goal_id: UUID | None = None
    tags: list[str] | None = Field(default=None, max_length=50)
    sort_order: int | None = None


class StepIn(BaseModel):
    title: StepTitle


class StepUpdate(BaseModel):
    title: StepTitle | None = None
    done: bool | None = None


class StepOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    title: str
    sort_order: int
    done_at: datetime | None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def done(self) -> bool:
        return self.done_at is not None


class GoalOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    group_id: UUID
    title: str
    kind: GoalKind
    status: GoalStatus
    description: str | None
    why: str | None
    success_criteria: str | None
    priority: int
    effort: Effort | None
    unit: str | None
    target_value: float | None
    cadence: Cadence | None
    cadence_target: float | None
    min_daily_value: float | None
    manual_progress: int | None
    start_date: date
    deadline: date | None
    parent_goal_id: UUID | None
    tags: list[str]
    sort_order: int
    completed_at: datetime | None
    created_at: datetime
    status_note: str | None = None
    blocked_by_links: bool = False
    # computed by services.progress
    progress: float = 0.0
    progress_label: str = ""
    expected_progress: float | None = None
    pace_gap: float | None = None
    steps_done: int = 0
    steps_total: int = 0
    last_entry_date: date | None = None
    #: "subtasks" when `progress` is the average of the goal's counted subtasks.
    progress_source: Literal["own", "subtasks"] = "own"
    own_progress: float = 0.0
    subtasks_counted: int = 0


class StatusChangeOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    from_status: GoalStatus
    to_status: GoalStatus
    comment: str | None
    automatic: bool
    created_at: datetime


class GoalDetailOut(GoalOut):
    steps: list[StepOut] = Field(default_factory=list)
    recent_entries: list[EntryOut] = Field(default_factory=list)
    ancestors: list[GoalRef] = Field(default_factory=list)  # root first, direct parent last
    children: list[GoalOut] = Field(default_factory=list)
    links: list[LinkOut] = Field(default_factory=list)
    artefact_count: int = 0
    status_history: list[StatusChangeOut] = Field(default_factory=list)
