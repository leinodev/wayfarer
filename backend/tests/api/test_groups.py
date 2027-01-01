from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Goal, GoalKind, GoalStatus, User
from tests.factories import make_entry, make_goal, make_group, make_step


def test_create_group_returns_201_with_defaults(auth_client: TestClient) -> None:
    r = auth_client.post("/api/groups", json={"name": "  Internship "})
    assert r.status_code == 201
    body = r.json()
    assert body["name"] == "Internship"
    assert body["color"] == "green"
    assert body["icon"] == "target"
    assert body["archived_at"] is None
    assert body["goal_count"] == 0
    assert body["avg_progress"] is None


def test_new_groups_are_appended_to_the_end(auth_client: TestClient) -> None:
    for name in ("Health", "Study", "Internship"):
        auth_client.post("/api/groups", json={"name": name})
    names = [g["name"] for g in auth_client.get("/api/groups").json()]
    assert names == ["Health", "Study", "Internship"]


@pytest.mark.parametrize(
    "payload",
    [{"name": ""}, {"name": "   "}, {"name": "x" * 81}, {"name": "Ok", "color": "purple"}],
)
def test_create_group_validates(auth_client: TestClient, payload: dict[str, str]) -> None:
    assert auth_client.post("/api/groups", json=payload).status_code == 422


def test_duplicate_group_name_conflicts(auth_client: TestClient) -> None:
    auth_client.post("/api/groups", json={"name": "Health"})
    r = auth_client.post("/api/groups", json={"name": "Health"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "conflict"


def test_get_group(auth_client: TestClient, db: Session, user: User) -> None:
    group = make_group(db, user, name="Health", color="red")
    r = auth_client.get(f"/api/groups/{group.id}")
    assert r.status_code == 200
    assert r.json()["color"] == "red"


def test_missing_group_is_404(auth_client: TestClient) -> None:
    r = auth_client.get("/api/groups/00000000-0000-4000-8000-000000000000")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_update_group(auth_client: TestClient, db: Session, user: User) -> None:
    group = make_group(db, user, name="Health")
    r = auth_client.patch(
        f"/api/groups/{group.id}", json={"name": "Body & Mind", "color": "teal", "icon": "heart"}
    )
    assert r.status_code == 200
    assert (r.json()["name"], r.json()["color"], r.json()["icon"]) == (
        "Body & Mind",
        "teal",
        "heart",
    )


def test_rename_to_existing_name_conflicts(
    auth_client: TestClient, db: Session, user: User
) -> None:
    make_group(db, user, name="Health")
    study = make_group(db, user, name="Study")
    assert auth_client.patch(f"/api/groups/{study.id}", json={"name": "Health"}).status_code == 409


def test_archive_hides_group_from_default_list(
    auth_client: TestClient, db: Session, user: User
) -> None:
    group = make_group(db, user, name="Old")
    r = auth_client.patch(f"/api/groups/{group.id}", json={"archived": True})
    assert r.json()["archived_at"] is not None
    assert auth_client.get("/api/groups").json() == []
    archived = auth_client.get("/api/groups", params={"include_archived": "true"}).json()
    assert [g["name"] for g in archived] == ["Old"]
    r = auth_client.patch(f"/api/groups/{group.id}", json={"archived": False})
    assert r.json()["archived_at"] is None


def test_delete_group_cascades_to_goals(auth_client: TestClient, db: Session, user: User) -> None:
    group = make_group(db, user)
    make_goal(db, user, group)
    assert auth_client.delete(f"/api/groups/{group.id}").status_code == 204
    assert auth_client.get(f"/api/groups/{group.id}").status_code == 404
    db.expire_all()
    assert db.scalars(select(Goal).where(Goal.group_id == group.id)).all() == []


def test_reorder_groups(auth_client: TestClient, db: Session, user: User) -> None:
    a, b, c = (make_group(db, user, name=n, sort_order=i) for i, n in enumerate("ABC"))
    r = auth_client.post("/api/groups/reorder", json={"ids": [str(c.id), str(a.id), str(b.id)]})
    assert r.status_code == 200
    assert [g["name"] for g in r.json()] == ["C", "A", "B"]
    assert [g["name"] for g in auth_client.get("/api/groups").json()] == ["C", "A", "B"]


def test_reorder_rejects_duplicates(auth_client: TestClient, db: Session, user: User) -> None:
    a = make_group(db, user)
    r = auth_client.post("/api/groups/reorder", json={"ids": [str(a.id), str(a.id)]})
    assert r.status_code == 422


def test_group_stats(auth_client: TestClient, db: Session, user: User) -> None:
    group = make_group(db, user, name="Internship")
    applications = make_goal(
        db, user, group, kind=GoalKind.TARGET, target_value=Decimal(10), start_date=date(2026, 1, 1)
    )
    make_entry(db, applications, date(2026, 1, 5), 4)  # 40%
    visa = make_goal(db, user, group, kind=GoalKind.MILESTONE)
    make_step(db, visa, done_at=datetime(2026, 1, 2, tzinfo=UTC))
    make_step(db, visa)  # 1 / 2 = 50%
    make_goal(db, user, group, status=GoalStatus.PAUSED)  # counted, not averaged
    make_goal(db, user, group, status=GoalStatus.COMPLETED)  # neither

    body = auth_client.get(f"/api/groups/{group.id}").json()
    assert body["goal_count"] == 3
    assert body["avg_progress"] == pytest.approx(0.45)


def test_groups_require_auth(client: TestClient) -> None:
    assert client.get("/api/groups").status_code == 401
