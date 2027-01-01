"""Every user-owned resource is invisible to other users: 404, never 403, never leaked in lists."""

from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import LinkKind, User
from tests.factories import (
    make_checkin,
    make_entry,
    make_goal,
    make_group,
    make_link,
    make_step,
)


def test_other_users_group_is_not_found(
    auth_client: TestClient, db: Session, other_user: User
) -> None:
    theirs = make_group(db, other_user, name="Private")
    url = f"/api/groups/{theirs.id}"
    assert auth_client.get(url).status_code == 404
    assert auth_client.patch(url, json={"name": "Mine now"}).status_code == 404
    assert auth_client.delete(url).status_code == 404
    assert auth_client.get("/api/groups").json() == []
    r = auth_client.post("/api/groups/reorder", json={"ids": [str(theirs.id)]})
    assert r.status_code == 404


def test_other_users_goal_and_steps_are_not_found(
    auth_client: TestClient, db: Session, other_user: User
) -> None:
    theirs = make_goal(db, other_user)
    step = make_step(db, theirs)
    url = f"/api/goals/{theirs.id}"
    assert auth_client.get(url).status_code == 404
    assert auth_client.patch(url, json={"title": "Mine"}).status_code == 404
    assert auth_client.delete(url).status_code == 404
    assert auth_client.get("/api/goals").json() == []
    assert auth_client.post(f"{url}/steps", json={"title": "x"}).status_code == 404
    assert auth_client.patch(f"{url}/steps/{step.id}", json={"done": True}).status_code == 404
    assert auth_client.delete(f"{url}/steps/{step.id}").status_code == 404


def test_other_users_entries_are_not_reachable(
    auth_client: TestClient, db: Session, other_user: User
) -> None:
    theirs = make_goal(db, other_user)
    make_entry(db, theirs, date(2026, 1, 2), 3)
    base = f"/api/goals/{theirs.id}/entries"
    assert auth_client.get(base).status_code == 404
    assert auth_client.put(f"{base}/2026-01-02", json={"value": 9}).status_code == 404
    assert auth_client.post(f"{base}/2026-01-02/increment", json={"delta": 1}).status_code == 404
    assert auth_client.delete(f"{base}/2026-01-02").status_code == 404


def test_checkins_are_per_user(auth_client: TestClient, db: Session, other_user: User) -> None:
    make_checkin(db, other_user, date(2026, 1, 2), mood=1)
    assert auth_client.get("/api/checkins/2026-01-02").status_code == 404
    assert (
        auth_client.get("/api/checkins", params={"from": "2026-01-01", "to": "2026-01-31"}).json()
        == []
    )
    # Writing the same date creates the caller's own check-in, leaving the other untouched.
    assert auth_client.put("/api/checkins/2026-01-02", json={"mood": 5}).status_code == 200
    assert auth_client.delete("/api/checkins/2026-01-02").status_code == 204
    assert auth_client.delete("/api/checkins/2026-01-02").status_code == 404


def test_same_group_name_is_allowed_across_users(
    auth_client: TestClient, db: Session, other_user: User
) -> None:
    make_group(db, other_user, name="Health")
    assert auth_client.post("/api/groups", json={"name": "Health"}).status_code == 201


def test_other_users_links_and_graph_are_not_reachable(
    auth_client: TestClient, db: Session, user: User, other_user: User
) -> None:
    mine = make_goal(db, user)
    a, b = make_goal(db, other_user), make_goal(db, other_user)
    theirs = make_link(db, a, b, LinkKind.SUPPORTS)
    body = {"target_goal_id": str(b.id), "kind": "related"}
    assert auth_client.post(f"/api/goals/{a.id}/links", json=body).status_code == 404
    assert auth_client.delete(f"/api/goals/{a.id}/links/{theirs.id}").status_code == 404
    assert auth_client.delete(f"/api/goals/{mine.id}/links/{theirs.id}").status_code == 404
    graph = auth_client.get("/api/graph").json()
    ids = {n["id"] for n in graph["nodes"]}
    assert str(a.id) not in ids
    assert str(mine.id) in ids
    assert all(e["id"] != str(theirs.id) for e in graph["edges"])


def test_other_users_goals_are_not_on_the_calendar(
    auth_client: TestClient, db: Session, user: User, other_user: User
) -> None:
    mine = make_goal(db, user, start_date=date(2026, 11, 1), deadline=date(2026, 11, 20))
    make_goal(db, other_user, start_date=date(2026, 11, 1), deadline=date(2026, 11, 20))
    body = auth_client.get(
        "/api/calendar", params={"from": "2026-11-01", "to": "2026-11-30"}
    ).json()
    assert [g["id"] for g in body["goals"]] == [str(mine.id)]


def test_other_users_artefacts_are_not_reachable(
    auth_client: TestClient, db: Session, user: User, other_user: User
) -> None:
    from tests.factories import make_artefact

    theirs = make_artefact(db, make_goal(db, other_user), title="Secret diary")
    mine = make_artefact(db, make_goal(db, user), title="Mine")
    base = f"/api/artefacts/{theirs.id}"
    assert auth_client.get(base).status_code == 404
    assert auth_client.patch(base, json={"title": "Pwned"}).status_code == 404
    assert auth_client.delete(base).status_code == 404
    assert [a["title"] for a in auth_client.get("/api/artefacts").json()] == ["Mine"]
    assert auth_client.get("/api/artefacts", params={"q": "diary"}).json() == []
    # Their unresolved [[Later]] must not resolve to my new "Later", nor show as its backlink.
    from app.models import ArtefactRef

    pending = ArtefactRef(
        user_id=other_user.id,
        source_artefact_id=theirs.id,
        target_title="Later",
        target_key="later",
    )
    db.add(pending)
    db.flush()
    r = auth_client.post("/api/artefacts", json={"goal_id": str(mine.goal_id), "title": "Later"})
    assert r.status_code == 201
    assert r.json()["backlinks"] == []
    db.refresh(pending)
    assert pending.target_artefact_id is None
    # And a title they use is free for me.
    r = auth_client.post(
        "/api/artefacts", json={"goal_id": str(mine.goal_id), "title": "Secret diary"}
    )
    assert r.status_code == 201


def test_other_users_artefacts_stay_out_of_the_graph(
    auth_client: TestClient, db: Session, user: User, other_user: User
) -> None:
    from tests.factories import make_artefact

    make_artefact(db, make_goal(db, other_user), title="Theirs")
    make_artefact(db, None, user=other_user, title="Their loose note")
    nodes = auth_client.get("/api/graph", params={"include_artefacts": "true"}).json()["nodes"]
    assert [n for n in nodes if n["type"] == "artefact"] == []
