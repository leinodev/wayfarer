"""GET /api/finances/graph over HTTP."""

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User
from tests.factories import make_goal, make_user
from tests.finances.factories import make_income, make_item, make_link

API = "/api/finances/graph"


def test_invalid_window(auth_client: TestClient) -> None:
    assert auth_client.get(f"{API}?window=decade").status_code == 422


def test_regular_graph(auth_client: TestClient, db: Session, user: User) -> None:
    goal = make_goal(db, user, title="Own a flat")
    salary = make_income(db, user, amount=Decimal("3000"))
    rent = make_item(db, user, amount=Decimal("900"), goal_id=goal.id)
    make_link(db, salary, rent)
    make_item(db, make_user(db), amount=Decimal("5"))
    r = auth_client.get(API)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["window"] == "regular" and out["range"] is None
    assert out["base_currency"] == "EUR"
    nodes = {n["id"]: n for n in out["nodes"]}
    assert set(nodes) == {str(salary.id), str(rent.id), f"goal:{goal.id}"}
    assert nodes[f"goal:{goal.id}"]["label"] == "Own a flat"
    assert nodes[f"goal:{goal.id}"]["goal_missing"] is False
    [funds] = [e for e in out["edges"] if e["type"] == "funds"]
    assert funds["value"] == 900
    assert out["totals"]["net"] == 2100
    assert out["totals"]["unallocated"] == 2100


def test_deleted_goal_is_missing(auth_client: TestClient, db: Session, user: User) -> None:
    goal = make_goal(db, user)
    make_item(db, user, goal_id=goal.id)
    db.delete(goal)
    db.flush()
    [node] = [n for n in auth_client.get(API).json()["nodes"] if n["type"] == "goal"]
    assert node["goal_missing"] is True


def test_window_range(auth_client: TestClient, db: Session, user: User) -> None:
    make_item(db, user)
    out = auth_client.get(f"{API}?window=year").json()
    assert out["range"] is not None and set(out["range"]) == {"from", "to"}
