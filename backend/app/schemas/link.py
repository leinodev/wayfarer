from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.models import Goal, GoalKind, GoalLink, GoalStatus, LinkKind
from app.schemas.common import OUT_CONFIG


class GoalRef(BaseModel):
    """Just enough of a goal to name and link to it."""

    model_config = OUT_CONFIG

    id: UUID
    title: str
    group_id: UUID
    kind: GoalKind
    status: GoalStatus


class LinkIn(BaseModel):
    target_goal_id: UUID
    kind: LinkKind


class LinkOut(BaseModel):
    """A link seen from one of its goals: `goal` is the other end."""

    model_config = OUT_CONFIG

    id: UUID
    kind: LinkKind
    direction: Literal["outgoing", "incoming", "none"]
    goal: GoalRef


def link_out(link: GoalLink, viewer_id: UUID, other: Goal) -> LinkOut:
    if link.kind == LinkKind.RELATED:
        direction: Literal["outgoing", "incoming", "none"] = "none"
    elif link.source_goal_id == viewer_id:
        direction = "outgoing"
    else:
        direction = "incoming"
    return LinkOut(
        id=link.id, kind=link.kind, direction=direction, goal=GoalRef.model_validate(other)
    )
