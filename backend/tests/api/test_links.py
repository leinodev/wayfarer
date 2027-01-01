"""Typed links between goals, in any group. Directed kinds read "source <kind> target"."""

import uuid

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import GoalLink, LinkKind, User
from tests.factories import make_goal, make_group, make_link


def link(client: TestClient, goal_id: uuid.UUID, target_id: uuid.UUID, kind: str) -> httpx.Response:
    return client.post(
        f"/api/goals/{goal_id}/links", json={"target_goal_id": str(target_id), "kind": kind}
    )


def test_directed_link_is_seen_from_both_ends(
    auth_client: TestClient, db: Session, user: User
) -> None:
    study = make_goal(db, user, make_group(db, user, name="Study"), title="Portfolio")
    career = make_goal(db, user, make_group(db, user, name="Career"), title="Apply")
    r = link(auth_client, study.id, career.id, "supports")
    assert r.status_code == 201, r.text
    assert r.json()["kind"] == "supports"
    assert r.json()["direction"] == "outgoing"
    assert r.json()["goal"]["title"] == "Apply"

    seen_from_target = auth_client.get(f"/api/goals/{career.id}").json()["links"]
    assert [(lk["direction"], lk["goal"]["title"]) for lk in seen_from_target] == [
        ("incoming", "Portfolio")
    ]


def test_related_is_undirected_and_stored_once(
    auth_client: TestClient, db: Session, user: User
) -> None:
    a, b = make_goal(db, user), make_goal(db, user)
    r = link(auth_client, a.id, b.id, "related")
    assert r.status_code == 201
    assert r.json()["direction"] == "none"
    assert link(auth_client, b.id, a.id, "related").status_code == 409
    assert len(db.scalars(select(GoalLink)).all()) == 1


def test_duplicate_is_a_conflict(auth_client: TestClient, db: Session, user: User) -> None:
    a, b = make_goal(db, user), make_goal(db, user)
    assert link(auth_client, a.id, b.id, "blocks").status_code == 201
    assert link(auth_client, a.id, b.id, "blocks").status_code == 409
    assert link(auth_client, a.id, b.id, "leads_to").status_code == 201


def test_reverse_of_a_directed_link_is_rejected(
    auth_client: TestClient, db: Session, user: User
) -> None:
    a, b = make_goal(db, user, title="Visa"), make_goal(db, user, title="Flight")
    make_link(db, a, b, LinkKind.BLOCKS)
    r = link(auth_client, b.id, a.id, "blocks")
    assert r.status_code == 422
    detail = r.json()["error"]["details"][0]
    assert detail["loc"] == ["body", "kind"]
    assert detail["msg"] == "Visa already blocks this goal"


def test_cannot_link_to_itself(auth_client: TestClient, db: Session, user: User) -> None:
    a = make_goal(db, user)
    r = link(auth_client, a.id, a.id, "related")
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"] == ["body", "target_goal_id"]


def test_target_must_belong_to_user(
    auth_client: TestClient, db: Session, user: User, other_user: User
) -> None:
    mine, theirs = make_goal(db, user), make_goal(db, other_user)
    assert link(auth_client, mine.id, theirs.id, "related").status_code == 404


def test_delete_from_either_end_only(auth_client: TestClient, db: Session, user: User) -> None:
    a, b, c = make_goal(db, user), make_goal(db, user), make_goal(db, user)
    ab = make_link(db, a, b, LinkKind.SUPPORTS)
    assert auth_client.delete(f"/api/goals/{c.id}/links/{ab.id}").status_code == 404
    assert auth_client.delete(f"/api/goals/{b.id}/links/{ab.id}").status_code == 204
    assert auth_client.get(f"/api/goals/{a.id}").json()["links"] == []


def test_detail_orders_links_outgoing_incoming_then_related(
    auth_client: TestClient, db: Session, user: User
) -> None:
    me = make_goal(db, user, title="Me")
    make_link(db, make_goal(db, user, title="Z in"), me, LinkKind.BLOCKS)
    make_link(db, me, make_goal(db, user, title="B out"), LinkKind.LEADS_TO)
    make_link(db, me, make_goal(db, user, title="R"), LinkKind.RELATED)
    make_link(db, me, make_goal(db, user, title="A out"), LinkKind.SUPPORTS)
    links = auth_client.get(f"/api/goals/{me.id}").json()["links"]
    assert [(lk["direction"], lk["goal"]["title"]) for lk in links] == [
        ("outgoing", "A out"),
        ("outgoing", "B out"),
        ("incoming", "Z in"),
        ("none", "R"),
    ]


def test_blocks_can_never_loop(auth_client: TestClient, db: Session, user: User) -> None:
    a, b, c = (make_goal(db, user, title=t) for t in ("Visa", "Flight", "Hotel"))
    make_link(db, a, b, LinkKind.BLOCKS)
    make_link(db, b, c, LinkKind.BLOCKS)
    r = link(auth_client, c.id, a.id, "blocks")
    assert r.status_code == 422
    detail = r.json()["error"]["details"][0]
    assert detail["loc"] == ["body", "kind"]
    assert detail["msg"] == "Visa already blocks this goal through other goals"


def test_other_kinds_may_loop(auth_client: TestClient, db: Session, user: User) -> None:
    a, b, c = make_goal(db, user), make_goal(db, user), make_goal(db, user)
    make_link(db, a, b, LinkKind.LEADS_TO)
    make_link(db, b, c, LinkKind.LEADS_TO)
    assert link(auth_client, c.id, a.id, "leads_to").status_code == 201
