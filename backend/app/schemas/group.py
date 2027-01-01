from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.schemas.common import OUT_CONFIG

GroupColor = Literal["green", "red", "teal", "sky", "violet", "amber", "rose", "slate"]
GroupName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
IconName = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,40}$")]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class GroupIn(BaseModel):
    name: GroupName
    description: Description | None = None
    color: GroupColor = "green"
    icon: IconName = "target"


class GroupUpdate(BaseModel):
    name: GroupName | None = None
    description: Description | None = None
    color: GroupColor | None = None
    icon: IconName | None = None
    archived: bool | None = None


class GroupOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    name: str
    description: str | None
    color: GroupColor
    icon: str
    sort_order: int
    archived_at: datetime | None
    created_at: datetime
    goal_count: int = 0
    avg_progress: float | None = None


class ReorderIn(BaseModel):
    ids: list[UUID] = Field(min_length=1, max_length=500)

    @field_validator("ids")
    @classmethod
    def _unique(cls, ids: list[UUID]) -> list[UUID]:
        if len(set(ids)) != len(ids):
            raise ValueError("ids must be unique")
        return ids
