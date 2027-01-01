"""The artefact ("shadow") layer of the graph, derived from the goal graph. Pure."""

import uuid
from datetime import UTC, datetime, timedelta

from app.schemas.graph import GraphEdge, GraphNode, GraphOut
from app.services.artefact_graph import DERIVED_PER_SIDE, ArtefactNodeData, add_artefact_layer

T0 = datetime(2026, 11, 1, tzinfo=UTC)
GROUP, A, B, C = (uuid.uuid4() for _ in range(4))


def goal_node(goal_id: uuid.UUID, depth: int = 1) -> GraphNode:
    return GraphNode(
        id=str(goal_id),
        type="goal",
        label=f"goal {goal_id}",
        group_id=str(GROUP),
        color="violet",
        kind="target",
        status="active",
        progress=0.5,
        depth=depth,
    )


def base_graph() -> GraphOut:
    """Group ⊃ A ⊃ (subtask) C; A --supports--> B."""
    group = GraphNode(
        id=str(GROUP),
        type="group",
        label="Study",
        group_id=str(GROUP),
        color="violet",
        kind=None,
        status=None,
        progress=None,
        depth=0,
    )
    return GraphOut(
        nodes=[group, goal_node(A), goal_node(B), goal_node(C, depth=2)],
        edges=[
            GraphEdge(
                id=f"c:{A}", source=str(GROUP), target=str(A), type="contains", directed=True
            ),
            GraphEdge(
                id=f"c:{B}", source=str(GROUP), target=str(B), type="contains", directed=True
            ),
            GraphEdge(id=f"s:{C}", source=str(A), target=str(C), type="subtask", directed=True),
            GraphEdge(id="link1", source=str(A), target=str(B), type="supports", directed=True),
        ],
    )


def art(goal: uuid.UUID | None, title: str, age_days: int = 0) -> ArtefactNodeData:
    return ArtefactNodeData(uuid.uuid4(), title, goal, T0 - timedelta(days=age_days))


def edges_of(graph: GraphOut, kind: str) -> list[GraphEdge]:
    return [e for e in graph.edges if e.type == kind]


def test_artefacts_attach_to_their_goals() -> None:
    note = art(A, "Syllabus")
    out = add_artefact_layer(base_graph(), [note], [])
    node = next(n for n in out.nodes if n.id == str(note.id))
    assert (node.type, node.label, node.goal_id, node.group_id, node.color, node.depth) == (
        "artefact",
        "Syllabus",
        str(A),
        str(GROUP),
        "violet",
        2,
    )
    assert node.kind is node.status is node.progress is None
    [edge] = edges_of(out, "attached")
    assert (edge.source, edge.target, edge.directed) == (str(A), str(note.id), False)


def test_goal_links_and_subtasks_derive_artefact_edges() -> None:
    on_a, on_b, on_c = art(A, "a"), art(B, "b"), art(C, "c")
    out = add_artefact_layer(base_graph(), [on_a, on_b, on_c], [])
    derived = {(e.source, e.target, e.via, e.directed) for e in edges_of(out, "derived")}
    assert derived == {
        (str(on_a.id), str(on_b.id), "supports", True),
        (str(on_a.id), str(on_c.id), "subtask", True),
    }


def test_contains_edges_are_not_mirrored_and_siblings_are_not_joined() -> None:
    out = add_artefact_layer(base_graph(), [art(A, "one"), art(A, "two")], [])
    assert edges_of(out, "derived") == []
    assert len(edges_of(out, "attached")) == 2


def test_derived_edges_use_the_newest_three_per_side() -> None:
    on_a = [art(A, f"a{i}", age_days=i) for i in range(5)]
    on_b = [art(B, f"b{i}", age_days=i) for i in range(5)]
    out = add_artefact_layer(base_graph(), on_a + on_b, [])
    derived = [e for e in edges_of(out, "derived") if e.via == "supports"]
    assert len(derived) == DERIVED_PER_SIDE**2 == 9
    newest = {str(a.id) for a in on_a[:3] + on_b[:3]}
    assert {e.source for e in derived} | {e.target for e in derived} == newest


def test_hidden_goals_hide_their_artefacts() -> None:
    hidden = uuid.uuid4()  # e.g. a completed goal left out of the graph
    out = add_artefact_layer(base_graph(), [art(hidden, "gone")], [])
    assert [n for n in out.nodes if n.type == "artefact"] == []


def test_unattached_artefacts_and_wikilinks() -> None:
    loose, on_a = art(None, "Loose"), art(A, "Syllabus")
    gone = uuid.uuid4()
    out = add_artefact_layer(
        base_graph(), [loose, on_a], [(loose.id, on_a.id), (on_a.id, gone), (loose.id, on_a.id)]
    )
    node = next(n for n in out.nodes if n.id == str(loose.id))
    assert (node.group_id, node.goal_id, node.color, node.depth) == (None, None, "slate", 0)
    [link] = edges_of(out, "wikilink")
    assert (link.source, link.target, link.directed) == (str(loose.id), str(on_a.id), True)


def test_the_input_graph_is_not_changed() -> None:
    graph = base_graph()
    before = graph.model_dump()
    add_artefact_layer(graph, [art(A, "x"), art(B, "y")], [])
    assert graph.model_dump() == before
