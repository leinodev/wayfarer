"""Finance settings, currencies, and user-defined categories with typed custom fields."""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User
from modules.finances.models import FinItemCategory
from tests.factories import make_user
from tests.finances.factories import make_category, make_field, make_item

API = "/api/finances"


def create_category(client: TestClient, **body: Any) -> dict[str, Any]:
    r = client.post(f"{API}/categories", json={"name": "Housing", "color": "sky"} | body)
    assert r.status_code == 201, r.text
    return r.json()


def add_field(client: TestClient, category_id: str, **body: Any) -> dict[str, Any]:
    r = client.post(f"{API}/categories/{category_id}/fields", json={"label": "Landlord"} | body)
    assert r.status_code == 201, r.text
    return r.json()


def test_requires_a_session(client: TestClient) -> None:
    assert client.get(f"{API}/categories").status_code == 401


def test_settings_default_to_eur_and_can_change(auth_client: TestClient) -> None:
    assert auth_client.get(f"{API}/settings").json() == {"base_currency": "EUR"}
    r = auth_client.put(f"{API}/settings", json={"base_currency": "USD"})
    assert r.status_code == 200
    assert auth_client.get(f"{API}/settings").json() == {"base_currency": "USD"}


def test_settings_reject_unknown_currencies(auth_client: TestClient) -> None:
    r = auth_client.put(f"{API}/settings", json={"base_currency": "XXX"})
    assert r.status_code == 422


def test_currencies_are_sorted_codes(auth_client: TestClient) -> None:
    codes = auth_client.get(f"{API}/currencies").json()
    assert "EUR" in codes and "USD" in codes
    assert codes == sorted(codes)


def test_create_and_list_categories(auth_client: TestClient) -> None:
    out = create_category(
        auth_client,
        name="  Rent  ",
        applies_to="expense",
        default_frequency="monthly",
        default_reminder_days=[10, 5, 3],
    )
    assert out["name"] == "Rent"
    assert out["applies_to"] == "expense"
    assert out["default_frequency"] == "monthly"
    assert out["default_reminder_days"] == [10, 5, 3]
    assert out["fields"] == []
    assert out["item_count"] == 0
    [listed] = auth_client.get(f"{API}/categories").json()
    assert listed["id"] == out["id"]


def test_category_names_are_unique_ignoring_case(auth_client: TestClient) -> None:
    create_category(auth_client, name="Housing")
    r = auth_client.post(f"{API}/categories", json={"name": "housing", "color": "rose"})
    assert r.status_code == 409


def test_update_and_delete_a_category(auth_client: TestClient) -> None:
    cat = create_category(auth_client)
    r = auth_client.patch(f"{API}/categories/{cat['id']}", json={"name": "Home", "color": "rose"})
    assert r.status_code == 200
    assert (r.json()["name"], r.json()["color"]) == ("Home", "rose")
    assert auth_client.delete(f"{API}/categories/{cat['id']}").status_code == 204
    assert auth_client.get(f"{API}/categories").json() == []


def test_invalid_categories(auth_client: TestClient) -> None:
    for body in (
        {"name": "", "color": "sky"},
        {"name": "A", "color": "plaid"},
        {"name": "A", "color": "sky", "default_reminder_days": [61]},
        {"name": "A", "color": "sky", "default_reminder_days": [3, 3]},
        {"name": "A", "color": "sky", "default_reminder_days": [1, 2, 3, 4, 5, 6]},
        {"name": "A", "color": "sky", "applies_to": "gifts"},
    ):
        assert auth_client.post(f"{API}/categories", json=body).status_code == 422, body


def test_fields_get_keys_from_their_labels(auth_client: TestClient) -> None:
    cat = create_category(auth_client)
    first = add_field(auth_client, cat["id"], label="Contract end", type="date", required=True)
    second = add_field(auth_client, cat["id"], label="Contract end!", type="text")
    assert (first["key"], second["key"]) == ("contract-end", "contract-end-2")
    assert first["required"] is True
    fields = auth_client.get(f"{API}/categories").json()[0]["fields"]
    assert [f["label"] for f in fields] == ["Contract end", "Contract end!"]


def test_select_fields_need_options_and_others_must_not_have_them(
    auth_client: TestClient,
) -> None:
    cat = create_category(auth_client)
    url = f"{API}/categories/{cat['id']}/fields"
    assert auth_client.post(url, json={"label": "Plan", "type": "select"}).status_code == 422
    bad = {"label": "Plan", "type": "select", "options": ["A", "A"]}
    assert auth_client.post(url, json=bad).status_code == 422
    text = {"label": "Note", "type": "text", "options": ["x"]}
    assert auth_client.post(url, json=text).status_code == 422
    ok = add_field(auth_client, cat["id"], label="Plan", type="select", options=["Basic", "Pro"])
    assert ok["options"] == ["Basic", "Pro"]


def test_at_most_thirty_fields(auth_client: TestClient) -> None:
    cat = create_category(auth_client)
    for i in range(30):
        add_field(auth_client, cat["id"], label=f"F{i}")
    r = auth_client.post(f"{API}/categories/{cat['id']}/fields", json={"label": "One more"})
    assert r.status_code == 422


def test_update_a_field(auth_client: TestClient) -> None:
    cat = create_category(auth_client)
    field = add_field(auth_client, cat["id"], label="Plan", type="select", options=["A"])
    url = f"{API}/categories/{cat['id']}/fields/{field['id']}"
    r = auth_client.patch(url, json={"label": "Tier", "options": ["A", "B"], "required": True})
    assert r.status_code == 200
    assert (r.json()["label"], r.json()["options"], r.json()["key"]) == ("Tier", ["A", "B"], "plan")
    assert auth_client.patch(url, json={"options": []}).status_code == 422


def test_deleting_a_field_strips_its_values(
    auth_client: TestClient, db: Session, user: User
) -> None:
    category = make_category(db, user)
    keep, drop = make_field(db, category), make_field(db, category)
    item = make_item(db, user, field_values={str(keep.id): "a", str(drop.id): "b"})
    db.add(FinItemCategory(user_id=user.id, item_id=item.id, category_id=category.id))
    db.flush()
    r = auth_client.delete(f"{API}/categories/{category.id}/fields/{drop.id}")
    assert r.status_code == 204
    db.refresh(item)
    assert item.field_values == {str(keep.id): "a"}


def test_deleting_a_category_strips_its_values_and_assignments(
    auth_client: TestClient, db: Session, user: User
) -> None:
    category, other = make_category(db, user), make_category(db, user)
    field, other_field = make_field(db, category), make_field(db, other)
    item = make_item(db, user, field_values={str(field.id): "a", str(other_field.id): "b"})
    for c in (category, other):
        db.add(FinItemCategory(user_id=user.id, item_id=item.id, category_id=c.id))
    db.flush()
    listed = {c["id"]: c for c in auth_client.get(f"{API}/categories").json()}
    assert listed[str(category.id)]["item_count"] == 1
    assert auth_client.delete(f"{API}/categories/{category.id}").status_code == 204
    db.refresh(item)
    assert item.field_values == {str(other_field.id): "b"}


def test_other_users_categories_are_not_found(auth_client: TestClient, db: Session) -> None:
    theirs = make_category(db, make_user(db))
    field = make_field(db, theirs)
    url = f"{API}/categories/{theirs.id}"
    assert auth_client.patch(url, json={"name": "Mine"}).status_code == 404
    assert auth_client.delete(url).status_code == 404
    assert auth_client.post(f"{url}/fields", json={"label": "X"}).status_code == 404
    assert auth_client.delete(f"{url}/fields/{field.id}").status_code == 404
    assert auth_client.get(f"{API}/categories").json() == []
