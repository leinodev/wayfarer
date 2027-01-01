"""The goal graph read model: groups, goals, subtask edges and links. Pure: no database access."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, cast

from app.models import CLOSED_STATUSES, DIRECTED_KINDS, GoalKind, GoalStatus, LinkKind
from app.schemas.graph import GraphEdge, GraphNode, GraphOut
from app.schemas.group import GroupColor
from app.services.goal_tree import MAX_GOAL_DEPTH

CLOSED = CLOSED_STATUSES


class GroupLike(Protocol):
    id: uuid.UUID
    name: str
    color: str


class LinkLike(Protocol):
    id: uuid.UUID
    source_goal_id: uuid.UUID
    target_goal_id: uuid.UUID
    kind: LinkKind


@dataclass(frozen=True)
class GoalNodeData:
    id: uuid.UUID
    group_id: uuid.UUID
    parent_goal_id: uuid.UUID | None
    title: str
    kind: GoalKind
    status: GoalStatus
    progress: float


def build_graph(
    groups: Sequence[GroupLike],
    goals: Sequence[GoalNodeData],
    links: Sequence[LinkLike],
    include_closed: bool,
) -> GraphOut:
    """Groups and their goals as a graph. Goals in groups not given are left out, and closed
    goals too unless `include_closed`. A subtask hangs off its nearest visible ancestor, or
    off its group when there is none."""
    # Group colours are validated on the way into the database.
    color = {g.id: cast(GroupColor, g.color) for g in groups}
    by_id = {g.id: g for g in goals}
    visible = {
        g.id: g for g in goals if g.group_id in color and (include_closed or g.status not in CLOSED)
    }

    def visible_parent(goal: GoalNodeData) -> GoalNodeData | None:
        parent_id = goal.parent_goal_id
        for _ in range(MAX_GOAL_DEPTH + 1):  # bounded even if the data had a cycle
            if parent_id is None or parent_id not in by_id:
                return None
            if parent_id in visible:
                return visible[parent_id]
            parent_id = by_id[parent_id].parent_goal_id
        return None

    parents = {gid: visible_parent(g) for gid, g in visible.items()}

    def depth(goal: GoalNodeData) -> int:
        level, parent = 1, parents[goal.id]
        while parent is not None and level <= MAX_GOAL_DEPTH + 1:
            level, parent = level + 1, parents[parent.id]
        return level

    nodes = [
        GraphNode(
            id=str(g.id),
            type="group",
            label=g.name,
            group_id=str(g.id),
            color=color[g.id],
            kind=None,
            status=None,
            progress=None,
            depth=0,
        )
        for g in groups
    ]
    edges: list[GraphEdge] = []
    for goal in visible.values():
        nodes.append(
            GraphNode(
                id=str(goal.id),
                type="goal",
                label=goal.title,
                group_id=str(goal.group_id),
                color=color[goal.group_id],
                kind=goal.kind,
                status=goal.status,
                progress=goal.progress,
                depth=depth(goal),
            )
        )
        parent = parents[goal.id]
        if parent is None:
            edges.append(
                GraphEdge(
                    id=f"contains:{goal.id}",
                    source=str(goal.group_id),
                    target=str(goal.id),
                    type="contains",
                    directed=False,
                )
            )
        else:
            edges.append(
                GraphEdge(
                    id=f"subtask:{goal.id}",
                    source=str(parent.id),
                    target=str(goal.id),
                    type="subtask",
                    directed=True,
                )
            )

    for link in links:
        if link.source_goal_id in visible and link.target_goal_id in visible:
            edges.append(
                GraphEdge(
                    id=str(link.id),
                    source=str(link.source_goal_id),
                    target=str(link.target_goal_id),
                    type=link.kind,
                    directed=link.kind in DIRECTED_KINDS,
                )
            )
    return GraphOut(nodes=nodes, edges=edges)
