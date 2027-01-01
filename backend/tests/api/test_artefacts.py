"""Artefacts: markdown pages on goals, linked to each other by [[wikilinks]] and through goals."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Goal, LinkKind, User
from tests.factories import make_artefact, make_artefact_file, make_goal, make_group, make_link
from tests.fakes import FakeStorage


def create(client: TestClient, goal: Goal, title: str, body: str = "") -> dict[str, Any]:
    r = client.post("/api/artefacts", json={"goal_id": str(goal.id), "title": title, "body": body})
    assert r.status_code == 201, r.text
    return r.json()


def get(client: TestClient, artefact_id: str | uuid.UUID) -> dict[str, Any]:
    r = client.get(f"/api/artefacts/{artefact_id}")
    assert r.status_code == 200, r.text
    return r.json()


def test_create_on_own_goal(auth_client: TestClient, db: Session, user: User) -> None:
    goal = make_goal(db, user, title="ML course")
    out = create(auth_client, goal, "  Course   syllabus ", "## Plan")
    assert out["title"] == "Course syllabus"
    assert out["body"] == "## Plan"
    assert out["goal"]["title"] == "ML course"
    assert out["files"] == out["refs"] == out["backlinks"] == out["related"] == []


def test_cannot_create_on_someone_elses_goal(
    auth_client: TestClient, db: Session, other_user: User
) -> None:
    theirs = make_goal(db, other_user)
    r = auth_client.post("/api/artefacts", json={"goal_id": str(theirs.id), "title": "Mine"})
    assert r.status_code == 404


def test_titles_are_unique_ignoring_case(auth_client: TestClient, db: Session, user: User) -> None:
    goal = make_goal(db, user)
    create(auth_client, goal, "Course Syllabus")
    r = auth_client.post(
        "/api/artefacts", json={"goal_id": str(goal.id), "title": "course  syllabus"}
    )
    assert r.status_code == 409
    assert r.json()["error"]["message"] == "You already have an artefact called Course Syllabus"


def test_title_rules(auth_client: TestClient, db: Session, user: User) -> None:
    goal = make_goal(db, user)
    for bad in ["a[b", "x|y", "#tag", "   ", "x" * 121]:
        r = auth_client.post("/api/artefacts", json={"goal_id": str(goal.id), "title": bad})
        assert r.status_code == 422, bad
        assert r.json()["error"]["details"][0]["loc"] == ["body", "title"]


def test_wikilinks_resolve_when_the_target_appears(
    auth_client: TestClient, db: Session, user: User
) -> None:
    goal = make_goal(db, user)
    a = create(auth_client, goal, "A", "See [[B|bee]] and [[Nowhere]]. `[[not a link]]`")
    assert [(r["title"], r["key"], r["artefact"]) for r in a["refs"]] == [
        ("B", "b", None),
        ("Nowhere", "nowhere", None),
    ]

    b = create(auth_client, goal, "b")  # resolves case-insensitively
    a = get(auth_client, a["id"])
    assert a["refs"][0]["artefact"]["id"] == b["id"]
    assert [x["title"] for x in get(auth_client, b["id"])["backlinks"]] == ["A"]


def test_links_follow_a_rename_and_unresolve_on_delete(
    auth_client: TestClient, db: Session, user: User
) -> None:
    goal = make_goal(db, user)
    b = create(auth_client, goal, "B")
    a = create(auth_client, goal, "A", "[[B]]")
    r = auth_client.patch(f"/api/artefacts/{b['id']}", json={"title": "Renamed"})
    assert r.status_code == 200, r.text
    ref = get(auth_client, a["id"])["refs"][0]
    assert ref["title"] == "B"  # as written in A's body
    assert ref["artefact"]["title"] == "Renamed"

    assert auth_client.delete(f"/api/artefacts/{b['id']}").status_code == 204
    assert get(auth_client, a["id"])["refs"][0]["artefact"] is None


def test_renaming_into_an_unresolved_link_resolves_it(
    auth_client: TestClient, db: Session, user: User
) -> None:
    goal = make_goal(db, user)
    a = create(auth_client, goal, "A", "[[Later]]")
    c = create(auth_client, goal, "C")
    auth_client.patch(f"/api/artefacts/{c['id']}", json={"title": "later"})
    assert get(auth_client, a["id"])["refs"][0]["artefact"]["id"] == c["id"]


def test_editing_the_body_replaces_its_links(
    auth_client: TestClient, db: Session, user: User
) -> None:
    goal = make_goal(db, user)
    create(auth_client, goal, "B")
    a = create(auth_client, goal, "A", "[[B]]")
    r = auth_client.patch(f"/api/artefacts/{a['id']}", json={"body": "[[C]] only"})
    assert [x["title"] for x in r.json()["refs"]] == ["C"]


def test_a_self_link_stays_unresolved(auth_client: TestClient, db: Session, user: User) -> None:
    a = create(auth_client, make_goal(db, user), "Loop", "I am [[Loop]]")
    assert a["refs"][0]["artefact"] is None
    assert a["backlinks"] == []


def test_rename_conflict(auth_client: TestClient, db: Session, user: User) -> None:
    goal = make_goal(db, user)
    create(auth_client, goal, "Taken")
    b = create(auth_client, goal, "Free")
    r = auth_client.patch(f"/api/artefacts/{b['id']}", json={"title": "TAKEN"})
    assert r.status_code == 409
    # Changing only the case of its own title is fine.
    assert auth_client.patch(f"/api/artefacts/{b['id']}", json={"title": "FREE"}).status_code == 200


def test_detach_and_reattach(auth_client: TestClient, db: Session, user: User) -> None:
    goal, other = make_goal(db, user), make_goal(db, user, title="Other")
    a = create(auth_client, goal, "Note")
    r = auth_client.patch(f"/api/artefacts/{a['id']}", json={"goal_id": None})
    assert r.json()["goal"] is None
    r = auth_client.patch(f"/api/artefacts/{a['id']}", json={"goal_id": str(other.id)})
    assert r.json()["goal"]["title"] == "Other"


def test_cannot_attach_to_someone_elses_goal(
    auth_client: TestClient, db: Session, user: User, other_user: User
) -> None:
    a = create(auth_client, make_goal(db, user), "Note")
    theirs = make_goal(db, other_user)
    r = auth_client.patch(f"/api/artefacts/{a['id']}", json={"goal_id": str(theirs.id)})
    assert r.status_code == 404


def test_list_search_and_filters(auth_client: TestClient, db: Session, user: User) -> None:
    goal, other = make_goal(db, user), make_goal(db, user)
    make_artefact(db, goal, title="Syllabus", body="# Week 1\nRead **chapter 3** about 100% recall")
    make_artefact(db, other, title="Retro", body="went well")
    make_artefact(db, None, user=user, title="Loose", body="no goal")

    def titles(params: dict[str, str]) -> list[str]:
        r = auth_client.get("/api/artefacts", params=params)
        assert r.status_code == 200, r.text
        return sorted(a["title"] for a in r.json())

    assert titles({}) == ["Loose", "Retro", "Syllabus"]
    assert titles({"goal_id": str(goal.id)}) == ["Syllabus"]
    assert titles({"q": "CHAPTER"}) == ["Syllabus"]
    assert titles({"q": "retro"}) == ["Retro"]
    assert titles({"q": "100%"}) == ["Syllabus"]
    assert titles({"q": "%"}) == ["Syllabus"]  # % is literal, not a wildcard
    assert titles({"q": "_"}) == []
    assert titles({"unattached": "true"}) == ["Loose"]


def test_list_shows_excerpts_and_file_counts(
    auth_client: TestClient, db: Session, user: User
) -> None:
    artefact = make_artefact(
        db, make_goal(db, user), title="Syllabus", body="# Week 1\n**Read** it"
    )
    make_artefact_file(db, artefact)
    make_artefact_file(db, artefact, status=None)  # pending uploads aren't counted
    [summary] = auth_client.get("/api/artefacts").json()
    assert summary["excerpt"] == "Week 1 Read it"
    assert summary["file_count"] == 1
    assert "body" not in summary


def test_delete_removes_its_stored_files(
    auth_client: TestClient, db: Session, user: User, storage: FakeStorage
) -> None:
    artefact = make_artefact(db, make_goal(db, user))
    f = make_artefact_file(db, artefact)
    storage.put(f.storage_key, f.size_bytes, f.content_type)
    assert auth_client.delete(f"/api/artefacts/{artefact.id}").status_code == 204
    assert storage.deleted == [f.storage_key]
    assert auth_client.get(f"/api/artefacts/{artefact.id}").status_code == 404


def test_related_through_goal_links_and_subtasks(
    auth_client: TestClient, db: Session, user: User
) -> None:
    group = make_group(db, user)
    course = make_goal(db, user, group, title="Course")
    portfolio = make_goal(db, user, group, title="Portfolio", parent_goal_id=course.id)
    apply = make_goal(db, user, make_group(db, user), title="Apply")
    make_link(db, portfolio, apply, LinkKind.SUPPORTS)

    brief = make_artefact(db, portfolio, title="Brief")
    make_artefact(db, portfolio, title="Sibling")  # same goal: not "related"
    make_artefact(db, course, title="Syllabus")
    make_artefact(db, apply, title="CV")

    related = get(auth_client, brief.id)["related"]
    assert sorted(
        (r["artefact"]["title"], r["goal"]["title"], r["via"], r["direction"]) for r in related
    ) == [
        ("CV", "Apply", "supports", "outgoing"),
        ("Syllabus", "Course", "subtask", "incoming"),
    ]


def test_goal_detail_counts_artefacts_and_delete_keeps_them(
    auth_client: TestClient, db: Session, user: User
) -> None:
    goal = make_goal(db, user)
    a = create(auth_client, goal, "Keep")
    create(auth_client, goal, "Also keep")
    assert auth_client.get(f"/api/goals/{goal.id}").json()["artefact_count"] == 2
    assert auth_client.delete(f"/api/goals/{goal.id}").status_code == 204
    assert get(auth_client, a["id"])["goal"] is None
