"""Assets and liabilities: types, optional dated values, items they generate, net worth."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User
from modules.finances.models import FinFxRate, Frequency, ItemKind
from tests.factories import make_goal, make_user
from tests.finances.factories import make_asset, make_income, make_item, make_valuation

API = "/api/finances/assets"
LIABILITIES = {"mortgage", "loan", "credit_card", "debt_owed"}


def body(**kw: Any) -> dict[str, Any]:
    return {"type": "current_account", "name": "Main account", "currency": "EUR"} | kw


def create(client: TestClient, **kw: Any) -> dict[str, Any]:
    r = client.post(API, json=body(**kw))
    assert r.status_code == 201, r.text
    return r.json()


def details(r: Any) -> list[dict[str, Any]]:
    return r.json()["error"]["details"]


def valuations(client: TestClient, asset_id: str) -> list[dict[str, Any]]:
    r = client.get(f"{API}/{asset_id}/valuations")
    assert r.status_code == 200, r.text
    return r.json()


def test_requires_a_session(client: TestClient) -> None:
    assert client.get(API).status_code == 401
    assert client.get("/api/finances/net-worth").status_code == 401


def test_asset_type_catalogue(auth_client: TestClient) -> None:
    r = auth_client.get("/api/finances/asset-types")
    assert r.status_code == 200
    types = {t["type"]: t for t in r.json()}
    assert len(types) == 26
    assert {t for t, d in types.items() if d["liability"]} == LIABILITIES
    assert types["real_estate"]["label"] == "Real estate"
    assert types["real_estate"]["group"] == "Property"
    estate_fields = {f["key"]: f for f in types["real_estate"]["fields"]}
    assert estate_fields["kind"]["type"] == "select"
    assert "Flat" in estate_fields["kind"]["options"]
    assert {f["key"] for f in types["current_account"]["fields"]} == {"institution", "last4"}
    assert types["other"]["fields"] == []


def test_an_asset_may_have_no_value(auth_client: TestClient) -> None:
    out = create(auth_client)
    assert out["type"] == "current_account" and out["liability"] is False
    assert out["value"] is None and out["value_on"] is None and out["value_base"] is None
    assert out["items"] == []
    assert out["monthly_income_base"] == 0 and out["monthly_expense_base"] == 0
    assert out["monthly_net_base"] == 0
    assert valuations(auth_client, out["id"]) == []


def test_create_read_update_delete(auth_client: TestClient) -> None:
    out = create(
        auth_client,
        type="real_estate",
        name="Flat",
        value="250000",
        value_on="2026-01-15",
        acquired_on="2019-05-01",
        acquired_price="180000",
        notes="Two rooms",
        details={"kind": "Flat", "location": "Tbilisi", "area": 54},
    )
    assert out["value"] == 250000 and out["value_on"] == "2026-01-15"
    assert out["value_base"] == 250000
    assert out["acquired_price"] == 180000 and out["acquired_on"] == "2019-05-01"
    assert out["details"] == {"kind": "Flat", "location": "Tbilisi", "area": 54}
    assert [v["value"] for v in valuations(auth_client, out["id"])] == [250000]
    assert auth_client.get(f"{API}/{out['id']}").json()["name"] == "Flat"
    r = auth_client.patch(f"{API}/{out['id']}", json={"name": "Old flat", "notes": ""})
    assert r.status_code == 200 and r.json()["name"] == "Old flat"
    assert auth_client.delete(f"{API}/{out['id']}").status_code == 204
    assert auth_client.get(f"{API}/{out['id']}").status_code == 404


def test_value_without_a_date_is_dated_today(auth_client: TestClient) -> None:
    out = create(auth_client, value="10")
    assert out["value"] == 10 and out["value_on"] is not None


def test_valuation_history_sets_the_current_value(auth_client: TestClient) -> None:
    asset = create(auth_client, type="fund", name="ETF")
    url = f"{API}/{asset['id']}/valuations"
    assert (
        auth_client.post(url, json={"valued_on": "2026-03-01", "value": "9000"}).status_code == 201
    )
    assert (
        auth_client.post(url, json={"valued_on": "2025-06-01", "value": "8000"}).status_code == 201
    )
    got = auth_client.get(f"{API}/{asset['id']}").json()
    assert got["value"] == 9000 and got["value_on"] == "2026-03-01"
    # Same day again: the value is replaced, not duplicated.
    r = auth_client.post(url, json={"valued_on": "2026-03-01", "value": "9500"})
    assert r.status_code == 201
    history = valuations(auth_client, asset["id"])
    assert [(v["valued_on"], v["value"]) for v in history] == [
        ("2026-03-01", 9500),
        ("2025-06-01", 8000),
    ]
    assert auth_client.delete(f"{url}/{history[0]['id']}").status_code == 204
    assert auth_client.get(f"{API}/{asset['id']}").json()["value"] == 8000
    assert auth_client.delete(f"{url}/{history[1]['id']}").status_code == 204
    assert auth_client.get(f"{API}/{asset['id']}").json()["value"] is None


def test_patching_the_value_records_a_valuation(auth_client: TestClient) -> None:
    asset = create(auth_client, type="vehicle", name="Car", value="12000", value_on="2025-01-01")
    r = auth_client.patch(f"{API}/{asset['id']}", json={"value": "10000", "value_on": "2026-01-01"})
    assert r.status_code == 200
    assert r.json()["value"] == 10000
    assert len(valuations(auth_client, asset["id"])) == 2


def test_invalid_assets(auth_client: TestClient) -> None:
    for kw in (
        {"type": "spaceship"},
        {"currency": "XXX"},
        {"name": "  "},
        {"value": "-1"},
        {"value": "1.234"},
        {"acquired_price": "-5"},
        {"notes": "x" * 5001},
    ):
        assert auth_client.post(API, json=body(**kw)).status_code == 422, kw
    asset = create(auth_client)
    bad = {"valued_on": "2026-01-01", "value": "-3"}
    assert auth_client.post(f"{API}/{asset['id']}/valuations", json=bad).status_code == 422


def test_type_specific_details_are_validated(auth_client: TestClient) -> None:
    out = create(auth_client, details={"institution": "TBC", "last4": "4821", "nonsense": 1})
    assert out["details"] == {"institution": "TBC", "last4": "4821"}
    # Only the last four digits: a full account number is refused, never stored.
    for last4 in ("GE29NB0000000101904917", "12a4", "123"):
        r = auth_client.post(API, json=body(details={"last4": last4}))
        assert r.status_code == 422, last4
        assert details(r)[0]["loc"] == ["body", "details", "last4"]
    r = auth_client.post(API, json=body(type="real_estate", details={"kind": "Castle"}))
    assert r.status_code == 422
    r = auth_client.post(API, json=body(type="listed_shares", details={"quantity": "lots"}))
    assert r.status_code == 422


def test_changing_the_type_drops_details_of_the_old_type(auth_client: TestClient) -> None:
    out = create(auth_client, details={"institution": "TBC"})
    r = auth_client.patch(f"{API}/{out['id']}", json={"type": "crypto"})
    assert r.status_code == 200
    assert r.json()["details"] == {} and r.json()["type"] == "crypto"


def test_liabilities(auth_client: TestClient) -> None:
    out = create(auth_client, type="mortgage", name="Mortgage", value="180000")
    assert out["liability"] is True


def test_goal_binding(auth_client: TestClient, db: Session, user: User) -> None:
    goal = make_goal(db, user, title="Own a flat")
    out = create(auth_client, goal_id=str(goal.id))
    assert out["goal"]["title"] == "Own a flat" and out["goal_missing"] is False
    foreign = make_goal(db, make_user(db))
    r = auth_client.post(API, json=body(goal_id=str(foreign.id)))
    assert r.status_code == 422
    assert details(r)[0]["loc"] == ["body", "goal_id"]


def test_other_users_assets_are_invisible(auth_client: TestClient, db: Session) -> None:
    theirs = make_asset(db, make_user(db))
    assert auth_client.get(API).json() == []
    assert auth_client.get(f"{API}/{theirs.id}").status_code == 404
    assert auth_client.patch(f"{API}/{theirs.id}", json={"name": "x"}).status_code == 404
    assert auth_client.delete(f"{API}/{theirs.id}").status_code == 404
    assert auth_client.get(f"{API}/{theirs.id}/valuations").status_code == 404


def test_archived_assets_are_hidden_by_default(auth_client: TestClient) -> None:
    out = create(auth_client)
    r = auth_client.patch(f"{API}/{out['id']}", json={"archived": True})
    assert r.json()["archived"] is True
    assert auth_client.get(API).json() == []
    assert [a["id"] for a in auth_client.get(f"{API}?archived=true").json()] == [out["id"]]


def test_items_an_asset_generates(auth_client: TestClient, db: Session, user: User) -> None:
    flat = make_asset(db, user, type="real_estate", name="Flat")
    make_income(db, user, title="Tenant rent", amount=Decimal("900"), asset_id=flat.id)
    make_item(db, user, title="Mortgage payment", amount=Decimal("600"), asset_id=flat.id)
    make_item(
        db, user, title="Repairs", amount=Decimal("2000"), frequency=Frequency.ONCE,
        asset_id=flat.id,
    )  # fmt: skip
    make_item(db, user, title="Unrelated", amount=Decimal("50"))
    out = auth_client.get(f"{API}/{flat.id}").json()
    assert sorted(i["title"] for i in out["items"]) == [
        "Mortgage payment",
        "Repairs",
        "Tenant rent",
    ]
    repairs = next(i for i in out["items"] if i["title"] == "Repairs")
    assert repairs["monthly_base"] is None  # one-time items have no monthly figure
    assert out["monthly_income_base"] == 900
    assert out["monthly_expense_base"] == 600
    assert out["monthly_net_base"] == 300


def test_deleting_an_asset_keeps_its_items(
    auth_client: TestClient, db: Session, user: User
) -> None:
    car = make_asset(db, user, type="vehicle", name="Car")
    fuel = make_item(db, user, title="Fuel", asset_id=car.id)
    assert auth_client.delete(f"{API}/{car.id}").status_code == 204
    got = auth_client.get(f"/api/finances/items/{fuel.id}").json()
    assert got["asset_id"] is None and got["asset"] is None


def test_value_in_the_base_currency(auth_client: TestClient, db: Session, user: User) -> None:
    db.add(FinFxRate(day=date(2026, 1, 2), quote="USD", rate=Decimal("1.1")))
    db.flush()
    out = create(auth_client, type="listed_shares", name="ACME", currency="USD", value="1100")
    assert out["value"] == 1100 and out["value_base"] == 1000


# --- net worth ----------------------------------------------------------------------------------


def test_net_worth(auth_client: TestClient, db: Session, user: User) -> None:
    flat = make_asset(db, user, type="real_estate", name="Flat")
    make_valuation(db, flat, date(2026, 1, 1), "250000")
    mortgage = make_asset(db, user, type="mortgage", name="Mortgage")
    make_valuation(db, mortgage, date(2026, 1, 1), "180000")
    make_asset(db, user, name="Main account")  # no value: counted as unvalued, not as zero
    sold = make_asset(
        db, user, type="vehicle", name="Old car", archived_at=datetime(2026, 2, 1, tzinfo=UTC)
    )
    make_valuation(db, sold, date(2026, 1, 1), "5000")
    other = make_asset(db, make_user(db), type="real_estate")
    make_valuation(db, other, date(2026, 1, 1), "999999")
    r = auth_client.get("/api/finances/net-worth")
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["base_currency"] == "EUR"
    assert out["assets"] == 250000 and out["liabilities"] == 180000 and out["net"] == 70000
    assert out["unvalued"] == 1
    assert out["warnings"] == []


def test_net_worth_history(auth_client: TestClient, db: Session, user: User) -> None:
    fund = make_asset(db, user, type="fund", name="ETF")
    make_valuation(db, fund, date(2000, 1, 1), "1000")
    make_valuation(db, fund, date(2099, 1, 1), "5000")  # after every point: never counted
    history = auth_client.get("/api/finances/net-worth").json()["history"]
    assert len(history) == 13
    days = [date.fromisoformat(p["date"]) for p in history]
    assert days == sorted(days)
    assert all(p["net"] == 1000 for p in history)


def test_net_worth_reports_values_without_a_rate(
    auth_client: TestClient, db: Session, user: User
) -> None:
    lari = make_asset(db, user, type="savings_account", currency="GEL")
    make_valuation(db, lari, date(2026, 1, 1), "3000")
    out = auth_client.get("/api/finances/net-worth").json()
    assert out["net"] == 0
    assert out["warnings"] == [{"asset_id": str(lari.id), "code": "no_rate"}]


# --- items bound to assets ----------------------------------------------------------------------

ITEMS = "/api/finances/items"


def item_body(**kw: Any) -> dict[str, Any]:
    return {
        "kind": "income",
        "title": "Tenant rent",
        "amount": "900",
        "currency": "EUR",
        "frequency": "monthly",
        "start_date": "2026-01-01",
    } | kw


def test_an_item_can_come_from_an_asset(auth_client: TestClient, db: Session, user: User) -> None:
    flat = make_asset(db, user, type="real_estate", name="Flat")
    r = auth_client.post(ITEMS, json=item_body(asset_id=str(flat.id)))
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["asset_id"] == str(flat.id)
    assert out["asset"] == {
        "id": str(flat.id),
        "name": "Flat",
        "type": "real_estate",
        "liability": False,
    }
    make_item(db, user, title="Other", kind=ItemKind.INCOME)
    listed = auth_client.get(f"{ITEMS}?asset_id={flat.id}").json()
    assert [i["id"] for i in listed] == [out["id"]]
    r = auth_client.patch(f"{ITEMS}/{out['id']}", json={"asset_id": None})
    assert r.status_code == 200 and r.json()["asset"] is None


def test_an_item_cannot_use_someone_elses_asset(auth_client: TestClient, db: Session) -> None:
    theirs = make_asset(db, make_user(db))
    r = auth_client.post(ITEMS, json=item_body(asset_id=str(theirs.id)))
    assert r.status_code == 422
    assert details(r)[0]["loc"] == ["body", "asset_id"]


# --- the flow graph never counts what an asset is worth -----------------------------------------


def test_graph_shows_assets_but_not_their_worth(
    auth_client: TestClient, db: Session, user: User
) -> None:
    flat = make_asset(db, user, type="real_estate", name="Flat")
    make_valuation(db, flat, date(2026, 1, 1), "300000")
    mortgage = make_asset(db, user, type="mortgage", name="Mortgage")
    make_valuation(db, mortgage, date(2026, 1, 1), "150000")
    rent = make_income(db, user, title="Tenant rent", amount=Decimal("900"), asset_id=flat.id)
    payment = make_item(db, user, title="Payment", amount=Decimal("600"), asset_id=mortgage.id)
    make_asset(db, user, name="Idle account")  # generates nothing: not drawn
    for window in ("regular", "1m", "year"):
        out = auth_client.get(f"/api/finances/graph?window={window}").json()
        nodes = {n["id"]: n for n in out["nodes"]}
        asset_nodes = {k: n for k, n in nodes.items() if n["type"] in ("asset", "liability")}
        assert set(asset_nodes) == {f"asset:{flat.id}", f"asset:{mortgage.id}"}, window
        assert nodes[f"asset:{flat.id}"]["label"] == "Flat"
        assert nodes[f"asset:{mortgage.id}"]["type"] == "liability"
        generates = {(e["source"], e["target"]) for e in out["edges"] if e["type"] == "generates"}
        assert generates == {
            (f"asset:{flat.id}", str(rent.id)),
            (f"asset:{mortgage.id}", str(payment.id)),
        }
        totals = out["totals"]
        assert totals["income"] == nodes[str(rent.id)]["value"], window
        assert totals["expense"] == nodes[str(payment.id)]["value"], window
        assert totals["income"] < 300000
    regular = auth_client.get("/api/finances/graph").json()
    assert regular["totals"]["income"] == 900 and regular["totals"]["net"] == 300
    assert {n["id"]: n for n in regular["nodes"]}[f"asset:{flat.id}"]["value"] == 900
