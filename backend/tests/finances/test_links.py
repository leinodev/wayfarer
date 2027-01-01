"""Funding connections between incomes and expenses (many-to-many)."""

from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from modules.finances.models import FinLink
from tests.factories import make_user
from tests.finances.factories import make_income, make_item, make_link

API = "/api/finances/links"


def link(client: TestClient, income: Any, expense: Any, **kw: Any) -> Any:
    return client.post(API, json={"income_id": str(income.id), "expense_id": str(expense.id)} | kw)


def test_requires_a_session(client: TestClient) -> None:
    assert client.post(API, json={}).status_code == 401


def test_full_funding_allocates_the_monthly_expense(
    auth_client: TestClient, db: Session, user: User
) -> None:
    salary = make_income(db, user, amount=Decimal("3000"))
    rent = make_item(db, user, amount=Decimal("1200"), frequency="quarterly")
    r = link(auth_client, salary, rent)
    assert r.status_code == 201, r.text
    out = r.json()
    assert (out["income_id"], out["expense_id"]) == (str(salary.id), str(rent.id))
    assert out["share_pct"] is None and out["amount"] is None
    assert Decimal(str(out["allocation"])) == Decimal("400.00")


def test_share_and_amount_allocations(auth_client: TestClient, db: Session, user: User) -> None:
    salary = make_income(db, user)
    rent = make_item(db, user, amount=Decimal("900"))
    phone = make_item(db, user, amount=Decimal("30"))
    shared = link(auth_client, salary, rent, share_pct=50).json()
    assert Decimal(str(shared["allocation"])) == Decimal("450.00")
    capped = link(auth_client, salary, phone, amount="40").json()
    assert Decimal(str(capped["allocation"])) == Decimal("30.00")


def test_one_time_pairs_have_no_allocation(
    auth_client: TestClient, db: Session, user: User
) -> None:
    bonus = make_income(db, user, frequency="once")
    out = link(auth_client, bonus, make_item(db, user)).json()
    assert out["allocation"] is None


def test_update_and_delete(auth_client: TestClient, db: Session, user: User) -> None:
    out = link(auth_client, make_income(db, user), make_item(db, user)).json()
    r = auth_client.patch(f"{API}/{out['id']}", json={"share_pct": 25})
    assert r.status_code == 200
    assert Decimal(str(r.json()["share_pct"])) == Decimal(25)
    r = auth_client.patch(f"{API}/{out['id']}", json={"share_pct": None, "amount": "10"})
    assert r.status_code == 200
    assert r.json()["share_pct"] is None
    assert auth_client.delete(f"{API}/{out['id']}").status_code == 204
    assert auth_client.delete(f"{API}/{out['id']}").status_code == 404


def test_invalid_links(auth_client: TestClient, db: Session, user: User) -> None:
    income, expense = make_income(db, user), make_item(db, user)
    swapped = link(auth_client, expense, income)
    assert swapped.status_code == 422
    assert swapped.json()["error"]["details"][0]["loc"] == ["body", "income_id"]
    assert link(auth_client, income, expense, share_pct=10, amount="5").status_code == 422
    assert link(auth_client, income, expense, share_pct=0).status_code == 422
    assert link(auth_client, income, expense, share_pct=101).status_code == 422
    out = link(auth_client, income, expense, share_pct=10).json()
    r = auth_client.patch(f"{API}/{out['id']}", json={"amount": "5"})
    assert r.status_code == 422


def test_duplicate_pair_conflicts(auth_client: TestClient, db: Session, user: User) -> None:
    income, expense = make_income(db, user), make_item(db, user)
    assert link(auth_client, income, expense).status_code == 201
    assert link(auth_client, income, expense).status_code == 409


def test_deleting_an_item_removes_its_links(
    auth_client: TestClient, db: Session, user: User
) -> None:
    income, expense = make_income(db, user), make_item(db, user)
    link_id = make_link(db, income, expense).id
    assert auth_client.delete(f"/api/finances/items/{expense.id}").status_code == 204
    db.expire_all()
    assert db.scalar(select(FinLink).where(FinLink.id == link_id)) is None


def test_isolation(auth_client: TestClient, db: Session, user: User) -> None:
    other = make_user(db)
    their_income, their_expense = make_income(db, other), make_item(db, other)
    mine = make_item(db, user)
    r = link(auth_client, their_income, mine)
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"] == ["body", "income_id"]
    theirs = make_link(db, their_income, their_expense)
    assert auth_client.patch(f"{API}/{theirs.id}", json={"share_pct": 5}).status_code == 404
    assert auth_client.delete(f"{API}/{theirs.id}").status_code == 404
