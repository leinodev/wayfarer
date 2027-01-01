"""Pure read models for the artefact layer: how artefacts relate through their goals."""

import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import cast

from app.models import Artefact
from app.schemas.artefact import Direction
from app.schemas.graph import GraphEdge, GraphNode, GraphOut, Via
from app.schemas.link import GoalRef

#: Artefacts per goal that take part in derived graph edges (most recently updated first), so
#: a goal with many artefacts doesn't turn the layer into a hairball: at most 3x3 per goal edge.
DERIVED_PER_SIDE = 3


@dataclass(frozen=True)
class ArtefactNodeData:
    id: uuid.UUID
    title: str
    goal_id: uuid.UUID | None
    updated_at: datetime


def add_artefact_layer(
    graph: GraphOut,
    artefacts: Sequence[ArtefactNodeData],
    refs: Sequence[tuple[uuid.UUID, uuid.UUID]],
    per_side: int = DERIVED_PER_SIDE,
) -> GraphOut:
    """The goal graph plus its shadow: artefacts of visible goals (and unattached ones),
    `attached` edges to their goals, `derived` edges mirroring every goal-to-goal edge between
    the newest `per_side` artefacts on each side, and resolved [[wikilinks]]. `contains` edges
    are never mirrored, and artefacts of the same goal are joined only through the goal.
    Returns a new graph; the input is not changed."""
    goals = {n.id: n for n in graph.nodes if n.type == "goal"}
    shown = [a for a in artefacts if a.goal_id is None or str(a.goal_id) in goals]
    nodes, edges = list(graph.nodes), list(graph.edges)

    by_goal: dict[str, list[ArtefactNodeData]] = defaultdict(list)
    for a in shown:
        goal = goals.get(str(a.goal_id)) if a.goal_id else None
        nodes.append(
            GraphNode(
                id=str(a.id),
                type="artefact",
                label=a.title,
                group_id=goal.group_id if goal else None,
                color=goal.color if goal else "slate",
                kind=None,
                status=None,
                progress=None,
                depth=goal.depth + 1 if goal else 0,
                goal_id=goal.id if goal else None,
            )
        )
        if goal:
            by_goal[goal.id].append(a)
            edges.append(
                GraphEdge(
                    id=f"attached:{a.id}",
                    source=goal.id,
                    target=str(a.id),
                    type="attached",
                    directed=False,
                )
            )
    newest = {
        gid: sorted(items, key=lambda a: a.updated_at, reverse=True)[:per_side]
        for gid, items in by_goal.items()
    }

    for e in graph.edges:
        if e.type == "contains" or e.source not in goals or e.target not in goals:
            continue
        for x in newest.get(e.source, []):
            for y in newest.get(e.target, []):
                edges.append(
                    GraphEdge(
                        id=f"derived:{e.id}:{x.id}:{y.id}",
                        source=str(x.id),
                        target=str(y.id),
                        type="derived",
                        directed=e.directed,
                        via=cast(Via, e.type),
                    )
                )

    shown_ids = {str(a.id) for a in shown}
    seen: set[tuple[str, str]] = set()
    for source, target in refs:
        pair = (str(source), str(target))
        if pair in seen or source == target or not shown_ids.issuperset(pair):
            continue
        seen.add(pair)
        edges.append(
            GraphEdge(
                id=f"wikilink:{source}:{target}",
                source=pair[0],
                target=pair[1],
                type="wikilink",
                directed=True,
            )
        )
    return GraphOut(nodes=nodes, edges=edges)


@dataclass(frozen=True)
class Neighbour:
    """A goal connected to the viewer's goal: by a link kind, or as parent/child ("subtask")."""

    goal: GoalRef
    via: str
    direction: Direction


@dataclass(frozen=True)
class Related:
    artefact: Artefact
    goal: GoalRef
    via: str
    direction: Direction


def related_artefacts(
    neighbours: Sequence[Neighbour], artefacts_by_goal: Mapping[uuid.UUID, Sequence[Artefact]]
) -> list[Related]:
    """Every artefact on each neighbouring goal (no cap: this is the detail page, not the
    graph), ordered by goal title then artefact title.

    Artefacts on the viewer's own goal are never "related": the goal already joins them.
    """
    out: list[Related] = []
    seen: set[tuple[uuid.UUID, str]] = set()
    for n in neighbours:
        for artefact in artefacts_by_goal.get(n.goal.id, []):
            if (artefact.id, n.via) not in seen:
                seen.add((artefact.id, n.via))
                out.append(Related(artefact, n.goal, n.via, n.direction))
    return sorted(out, key=lambda r: (r.goal.title.lower(), r.artefact.title.lower(), r.via))
