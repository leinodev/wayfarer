"""Income and expense items: CRUD, categories with typed fields, goal binding, base amounts."""

from datetime import date
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User
from modules.finances.models import FieldType, FinFxRate, FinItemCategory, ItemKind
from tests.factories import make_goal, make_user
from tests.finances.factories import make_category, make_field, make_income, make_item, make_link

API = "/api/finances/items"


def body(**kw: Any) -> dict[str, Any]:
    return {
        "kind": "expense",
        "title": "Rent",
        "amount": "950.00",
        "currency": "EUR",
        "frequency": "monthly",
        "start_date": "2026-01-01",
    } | kw


def create(client: TestClient, **kw: Any) -> dict[str, Any]:
    r = client.post(API, json=body(**kw))
    assert r.status_code == 201, r.text
    return r.json()


def details(r: Any) -> list[dict[str, Any]]:
    return r.json()["error"]["details"]


def test_requires_a_session(client: TestClient) -> None:
    assert client.get(API).status_code == 401


def test_create_read_update_delete(auth_client: TestClient) -> None:
    out = create(auth_client, reminder_days=[10, 3], notes="Flat")
    assert out["title"] == "Rent"
    assert Decimal(str(out["amount"])) == Decimal("950.00")
    assert out["reminder_days"] == [10, 3]
    assert out["categories"] == [] and out["funded_by"] == [] and out["funds"] == []
    assert out["goal"] is None and out["goal_missing"] is False
    got = auth_client.get(f"{API}/{out['id']}").json()
    assert got["id"] == out["id"]
    r = auth_client.patch(f"{API}/{out['id']}", json={"title": "Rent (new)", "amount": 1000})
    assert r.status_code == 200
    assert r.json()["title"] == "Rent (new)"
    assert auth_client.delete(f"{API}/{out['id']}").status_code == 204
    assert auth_client.get(f"{API}/{out['id']}").status_code == 404


def test_next_occurrence(auth_client: TestClient) -> None:
    out = create(auth_client, start_date="2020-01-31", frequency="monthly")
    assert out["next_occurrence"] is not None
    once = create(auth_client, start_date="2020-01-01", frequency="once")
    assert once["next_occurrence"] is None


def test_invalid_items(auth_client: TestClient) -> None:
    for kw in (
        {"amount": "0"},
        {"amount": "-5"},
        {"amount": "1.234"},
        {"currency": "XXX"},
        {"title": "  "},
        {"end_date": "2025-12-31"},
        {"reminder_days": [1, 1]},
        {"frequency": "daily"},
    ):
        assert auth_client.post(API, json=body(**kw)).status_code == 422, kw


def test_categories_and_typed_fields(auth_client: TestClient, db: Session, user: User) -> None:
    cat = make_category(db, user)
    due = make_field(db, cat, type=FieldType.DATE, required=True)
    plan = make_field(db, cat, type=FieldType.SELECT, options=["Basic", "Pro"])
    site = make_field(db, cat, type=FieldType.URL)
    values = {str(due.id): "2026-03-01", str(plan.id): "Pro", str(site.id): "https://x.example"}
    out = create(auth_client, category_ids=[str(cat.id)], field_values=values)
    assert [c["id"] for c in out["categories"]] == [str(cat.id)]
    assert out["field_values"] == values


def test_missing_required_field(auth_client: TestClient, db: Session, user: User) -> None:
    cat = make_category(db, user)
    due = make_field(db, cat, type=FieldType.DATE, required=True)
    r = auth_client.post(API, json=body(category_ids=[str(cat.id)]))
    assert r.status_code == 422
    assert details(r)[0]["loc"] == ["body", "field_values", str(due.id)]


def test_field_values_are_type_checked(auth_client: TestClient, db: Session, user: User) -> None:
    cat = make_category(db, user)
    cases = [
        (FieldType.NUMBER, "ten"),
        (FieldType.MONEY, -1),
        (FieldType.DATE, "tomorrow"),
        (FieldType.BOOLEAN, "yes"),
        (FieldType.URL, "javascript:alert(1)"),
        (FieldType.TEXT, "x" * 501),
    ]
    for field_type, bad in cases:
        field = make_field(db, cat, type=field_type)
        values = {str(field.id): bad}
        r = auth_client.post(API, json=body(category_ids=[str(cat.id)], field_values=values))
        assert r.status_code == 422, (field_type, bad)
    select = make_field(db, cat, type=FieldType.SELECT, options=["A"])
    values = {str(select.id): "B"}
    r = auth_client.post(API, json=body(category_ids=[str(cat.id)], field_values=values))
    assert r.status_code == 422


def test_values_of_unassigned_categories_are_dropped(
    auth_client: TestClient, db: Session, user: User
) -> None:
    mine, other = make_category(db, user), make_category(db, user)
    keep, drop = make_field(db, mine), make_field(db, other)
    values = {str(keep.id): "a", str(drop.id): "b", "nonsense": "c"}
    out = create(auth_client, category_ids=[str(mine.id)], field_values=values)
    assert out["field_values"] == {str(keep.id): "a"}


def test_category_scope_must_match_kind(auth_client: TestClient, db: Session, user: User) -> None:
    cat = make_category(db, user, applies_to="income")
    r = auth_client.post(API, json=body(kind="expense", category_ids=[str(cat.id)]))
    assert r.status_code == 422


def test_goal_binding(auth_client: TestClient, db: Session, user: User) -> None:
    goal = make_goal(db, user)
    out = create(auth_client, goal_id=str(goal.id))
    assert out["goal"]["id"] == str(goal.id) and out["goal"]["title"] == goal.title
    db.delete(goal)
    db.flush()
    got = auth_client.get(f"{API}/{out['id']}").json()
    assert got["goal"] is None and got["goal_missing"] is True


def test_someone_elses_goal_is_rejected(auth_client: TestClient, db: Session) -> None:
    theirs = make_goal(db, make_user(db))
    r = auth_client.post(API, json=body(goal_id=str(theirs.id)))
    assert r.status_code == 422
    assert details(r)[0]["loc"] == ["body", "goal_id"]


def test_list_filters_search_and_archive(auth_client: TestClient, db: Session, user: User) -> None:
    cat = make_category(db, user)
    rent = make_item(db, user, title="Monthly RENT")
    salary = make_income(db, user, title="Salary")
    make_item(db, user, title="Old rent", archived_at=date(2026, 1, 1))
    db.add(FinItemCategory(user_id=user.id, item_id=rent.id, category_id=cat.id))
    db.flush()

    def ids(query: str = "") -> set[str]:
        return {i["id"] for i in auth_client.get(f"{API}{query}").json()}

    assert ids() == {str(rent.id), str(salary.id)}
    assert ids("?kind=income") == {str(salary.id)}
    assert ids("?q=rent") == {str(rent.id)}
    assert ids(f"?category_id={cat.id}") == {str(rent.id)}
    assert len(ids("?archived=true")) == 3


def test_base_amounts_use_cached_rates(auth_client: TestClient, db: Session, user: User) -> None:
    db.add(FinFxRate(day=date(2026, 1, 2), quote="USD", rate=Decimal("1.25")))
    make_item(db, user, amount=Decimal("125.00"), currency="USD")
    make_item(db, user, amount=Decimal("1200.00"), frequency="annual")
    rows = sorted(auth_client.get(API).json(), key=lambda i: i["currency"])
    assert [Decimal(str(r["amount_base"])) for r in rows] == [Decimal("1200.00"), Decimal("100.00")]
    assert Decimal(str(rows[0]["monthly_base"])) == Decimal("100.00")


def test_missing_rate_gives_null_base(auth_client: TestClient, db: Session, user: User) -> None:
    make_item(db, user, currency="JPY")
    [row] = auth_client.get(API).json()
    assert row["amount_base"] is None


def test_kind_cannot_change_while_linked(auth_client: TestClient, db: Session, user: User) -> None:
    income, expense = make_income(db, user), make_item(db, user)
    make_link(db, income, expense)
    r = auth_client.patch(f"{API}/{expense.id}", json={"kind": "income"})
    assert r.status_code == 422
    got = auth_client.get(f"{API}/{expense.id}").json()
    assert got["kind"] == ItemKind.EXPENSE
    assert [f["id"] for f in got["funded_by"]] == [str(income.id)]
    assert got["funded_by"][0]["title"] == income.title


def test_isolation(auth_client: TestClient, db: Session) -> None:
    other = make_user(db)
    theirs, their_cat = make_item(db, other), make_category(db, other)
    assert auth_client.get(f"{API}/{theirs.id}").status_code == 404
    assert auth_client.patch(f"{API}/{theirs.id}", json={"title": "x"}).status_code == 404
    assert auth_client.delete(f"{API}/{theirs.id}").status_code == 404
    assert auth_client.get(API).json() == []
    r = auth_client.post(API, json=body(category_ids=[str(their_cat.id)]))
    assert r.status_code == 422
