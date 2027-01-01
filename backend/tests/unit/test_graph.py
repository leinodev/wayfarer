"""The graph read model: groups contain root goals, parents point at subtasks, links connect."""

import uuid
from dataclasses import dataclass

from app.models import GoalKind, GoalStatus, LinkKind
from app.schemas.graph import GraphOut
from app.services.graph import GoalNodeData, build_graph


@dataclass
class Group:
    id: uuid.UUID
    name: str
    color: str = "green"


@dataclass
class Link:
    id: uuid.UUID
    source_goal_id: uuid.UUID
    target_goal_id: uuid.UUID
    kind: LinkKind


G = Group(uuid.uuid4(), "Study", "violet")


def goal(
    title: str,
    parent: GoalNodeData | None = None,
    status: GoalStatus = GoalStatus.ACTIVE,
    group: Group = G,
) -> GoalNodeData:
    return GoalNodeData(
        id=uuid.uuid4(),
        group_id=group.id,
        parent_goal_id=parent.id if parent else None,
        title=title,
        kind=GoalKind.MILESTONE,
        status=status,
        progress=0.25,
    )


def edges(graph: GraphOut) -> set[tuple[str, str, str, bool]]:
    labels = {n.id: n.label for n in graph.nodes}
    return {(labels[e.source], e.type, labels[e.target], e.directed) for e in graph.edges}


def test_root_goals_hang_off_their_group_and_subtasks_off_their_parent() -> None:
    course = goal("Course")
    portfolio = goal("Portfolio", course)
    deploy = goal("Deploy", portfolio)
    graph = build_graph([G], [course, portfolio, deploy], [], include_closed=False)
    assert edges(graph) == {
        ("Study", "contains", "Course", False),
        ("Course", "subtask", "Portfolio", True),
        ("Portfolio", "subtask", "Deploy", True),
    }
    nodes = {n.label: n for n in graph.nodes}
    assert nodes["Study"].type == "group"
    assert nodes["Study"].depth == 0
    assert [nodes[t].depth for t in ("Course", "Portfolio", "Deploy")] == [1, 2, 3]
    assert nodes["Deploy"].color == "violet"
    assert nodes["Deploy"].progress == 0.25
    assert nodes["Study"].progress is None


def test_closed_goals_are_hidden_and_their_subtasks_reattach() -> None:
    course = goal("Course")
    done = goal("Done", course, status=GoalStatus.COMPLETED)
    leaf = goal("Leaf", done)
    hidden = build_graph([G], [course, done, leaf], [], include_closed=False)
    assert "Done" not in {n.label for n in hidden.nodes}
    assert ("Course", "subtask", "Leaf", True) in edges(hidden)

    shown = build_graph([G], [course, done, leaf], [], include_closed=True)
    assert ("Done", "subtask", "Leaf", True) in edges(shown)


def test_subtask_of_a_closed_root_attaches_to_the_group() -> None:
    root = goal("Root", status=GoalStatus.CANCELLED)
    child = goal("Child", root)
    graph = build_graph([G], [root, child], [], include_closed=False)
    assert edges(graph) == {("Study", "contains", "Child", False)}
    assert {n.label: n.depth for n in graph.nodes}["Child"] == 1


def test_links_keep_their_direction_and_drop_hidden_ends() -> None:
    health = Group(uuid.uuid4(), "Health", "rose")
    a, b = goal("A"), goal("B", group=health)
    gone = goal("Gone", status=GoalStatus.CANCELLED)
    links = [
        Link(uuid.uuid4(), a.id, b.id, LinkKind.SUPPORTS),
        Link(uuid.uuid4(), a.id, b.id, LinkKind.RELATED),
        Link(uuid.uuid4(), a.id, gone.id, LinkKind.BLOCKS),
    ]
    graph = build_graph([G, health], [a, b, gone], links, include_closed=False)
    link_edges = {e for e in edges(graph) if e[1] not in ("contains", "subtask")}
    assert link_edges == {("A", "supports", "B", True), ("A", "related", "B", False)}
    assert {e.id for e in graph.edges} >= {str(links[0].id), str(links[1].id)}


def test_goals_outside_the_given_groups_are_left_out() -> None:
    archived = Group(uuid.uuid4(), "Archived")
    graph = build_graph([G], [goal("Mine"), goal("Old", group=archived)], [], include_closed=True)
    assert {n.label for n in graph.nodes} == {"Study", "Mine"}
