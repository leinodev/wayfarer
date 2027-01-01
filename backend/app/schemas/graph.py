from typing import Literal

from pydantic import BaseModel

from app.models import GoalKind, GoalStatus, LinkKind
from app.schemas.common import OUT_CONFIG
from app.schemas.group import GroupColor

EdgeType = Literal["contains", "subtask", "attached", "derived", "wikilink"] | LinkKind
#: The goal edge a `derived` artefact edge mirrors.
Via = Literal["subtask"] | LinkKind


class GraphNode(BaseModel):
    """A group, a goal or an artefact. `depth`: 0 for groups, 1 for goals directly in a group,
    +1 per visible level of nesting below that; an artefact sits one below its goal (0 when
    unattached). `group_id` is null only for an unattached artefact."""

    model_config = OUT_CONFIG

    id: str
    type: Literal["group", "goal", "artefact"]
    label: str
    group_id: str | None
    color: GroupColor
    kind: GoalKind | None
    status: GoalStatus | None
    progress: float | None
    depth: int
    goal_id: str | None = None  # artefact -> its goal


class GraphEdge(BaseModel):
    """`contains`: group -> root goal. `subtask`: parent -> child. `attached`: goal -> artefact.
    `derived`: artefact -> artefact mirroring the goal edge in `via`. `wikilink`: source ->
    target of a [[link]]. Otherwise a goal link."""

    model_config = OUT_CONFIG

    id: str
    source: str
    target: str
    type: EdgeType
    directed: bool
    via: Via | None = None


class GraphOut(BaseModel):
    model_config = OUT_CONFIG

    nodes: list[GraphNode]
    edges: list[GraphEdge]
