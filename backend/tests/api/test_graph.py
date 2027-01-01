from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import GoalStatus, LinkKind, User
from tests.factories import make_goal, make_group, make_link


def test_graph_shows_groups_goals_subtasks_and_links(
    auth_client: TestClient, db: Session, user: User
) -> None:
    study = make_group(db, user, name="Study", color="violet")
    career = make_group(db, user, name="Career", color="sky")
    course = make_goal(db, user, study, title="Course")
    portfolio = make_goal(db, user, study, title="Portfolio", parent_goal_id=course.id)
    apply = make_goal(db, user, career, title="Apply")
    make_link(db, portfolio, apply, LinkKind.SUPPORTS)
    make_goal(db, user, career, title="Old", status=GoalStatus.COMPLETED)
    archived = make_group(db, user, name="Archived", archived_at=datetime.now(UTC))
    make_goal(db, user, archived, title="Hidden")

    body = auth_client.get("/api/graph").json()
    labels = {n["id"]: n["label"] for n in body["nodes"]}
    assert set(labels.values()) == {"Study", "Career", "Course", "Portfolio", "Apply"}
    assert {(labels[e["source"]], e["type"], labels[e["target"]]) for e in body["edges"]} == {
        ("Study", "contains", "Course"),
        ("Course", "subtask", "Portfolio"),
        ("Career", "contains", "Apply"),
        ("Portfolio", "supports", "Apply"),
    }
    portfolio_node = next(n for n in body["nodes"] if n["label"] == "Portfolio")
    assert portfolio_node["color"] == "violet"
    assert portfolio_node["depth"] == 2

    with_closed = auth_client.get("/api/graph", params={"include_closed": True}).json()
    assert "Old" in {n["label"] for n in with_closed["nodes"]}


def test_graph_requires_a_session(client: TestClient) -> None:
    assert client.get("/api/graph").status_code == 401


def test_artefact_layer_is_opt_in(auth_client: TestClient, db: Session, user: User) -> None:
    from tests.factories import make_artefact

    goal = make_goal(db, user, make_group(db, user), title="Course")
    note = make_artefact(db, goal, title="Syllabus")
    plain = auth_client.get("/api/graph").json()
    assert all(n["type"] != "artefact" for n in plain["nodes"])

    layered = auth_client.get("/api/graph", params={"include_artefacts": "true"}).json()
    [node] = [n for n in layered["nodes"] if n["type"] == "artefact"]
    assert (node["id"], node["label"], node["goal_id"]) == (str(note.id), "Syllabus", str(goal.id))
    assert any(e["type"] == "attached" and e["target"] == str(note.id) for e in layered["edges"])
