"""With no module enabled the API is exactly what it was, plus an empty /api/modules."""

import pytest
from fastapi.testclient import TestClient

from app.core import modules
from app.main import create_app

# The API before the module contract existed (feat/artefacts @ 8429f10).
CORE_OPERATIONS = {
    "DELETE /api/artefacts/{artefact_id}",
    "DELETE /api/artefacts/{artefact_id}/files/{file_id}",
    "DELETE /api/checkins/{checkin_date}",
    "DELETE /api/goals/{goal_id}",
    "DELETE /api/goals/{goal_id}/entries/{entry_date}",
    "DELETE /api/goals/{goal_id}/links/{link_id}",
    "DELETE /api/goals/{goal_id}/steps/{step_id}",
    "DELETE /api/groups/{group_id}",
    "GET /api/artefacts",
    "GET /api/artefacts/{artefact_id}",
    "GET /api/artefacts/{artefact_id}/files/{file_id}/content",
    "GET /api/calendar",
    "GET /api/checkins",
    "GET /api/checkins/{checkin_date}",
    "GET /api/dashboard",
    "GET /api/dashboard/burnup/{goal_id}",
    "GET /api/goals",
    "GET /api/goals/{goal_id}",
    "GET /api/goals/{goal_id}/entries",
    "GET /api/graph",
    "GET /api/groups",
    "GET /api/groups/{group_id}",
    "GET /api/health",
    "GET /api/insights",
    "GET /api/today",
    "GET /api/users/me",
    "PATCH /api/artefacts/{artefact_id}",
    "PATCH /api/goals/{goal_id}",
    "PATCH /api/goals/{goal_id}/steps/{step_id}",
    "PATCH /api/groups/{group_id}",
    "PATCH /api/users/me",
    "POST /api/artefacts",
    "POST /api/artefacts/{artefact_id}/files",
    "POST /api/artefacts/{artefact_id}/files/{file_id}/complete",
    "POST /api/auth/login",
    "POST /api/auth/logout",
    "POST /api/auth/register",
    "POST /api/goals",
    "POST /api/goals/{goal_id}/entries/{entry_date}/increment",
    "POST /api/goals/{goal_id}/links",
    "POST /api/goals/{goal_id}/steps",
    "POST /api/groups",
    "POST /api/groups/reorder",
    "POST /api/users/me/password",
    "PUT /api/checkins/{checkin_date}",
    "PUT /api/goals/{goal_id}/entries/{entry_date}",
}

# Operational endpoints added for production (product phase 1): readiness and server facts.
OPS_OPERATIONS = {"GET /api/health/ready", "GET /api/meta"}


# Account endpoints (product phase 2).
DATA_OPERATIONS = {
    "POST /api/users/me/exports",
    "GET /api/users/me/exports",
    "GET /api/users/me/exports/{export_id}/download",
    "POST /api/users/me/imports",
    "GET /api/users/me/imports/{import_id}",
    "POST /api/users/me/imports/{import_id}/start",
    "POST /api/users/me/deletion",
    "DELETE /api/users/me/deletion",
    "POST /api/auth/deletion/confirm",
    "POST /api/auth/deletion/cancel",
}

NOTIFICATION_OPERATIONS = {
    "GET /api/notifications/prefs",
    "PUT /api/notifications/prefs",
    "POST /api/notifications/push-subscriptions",
    "DELETE /api/notifications/push-subscriptions",
    "POST /api/notifications/unsubscribe",
    "POST /api/notifications/test",
}

BILLING_OPERATIONS = {
    "GET /api/billing",
    "POST /api/billing/checkout",
    "POST /api/billing/portal",
    "POST /api/billing/webhook",
}

ONBOARDING_OPERATIONS = {
    "GET /api/onboarding/templates",
    "POST /api/onboarding/complete",
    "POST /api/onboarding/skip",
    "GET /api/demo",
    "POST /api/demo",
    "DELETE /api/demo",
}

ACCOUNT_OPERATIONS = {
    "POST /api/auth/register/complete",
    "POST /api/auth/password/forgot",
    "POST /api/auth/password/reset",
    "POST /api/auth/verify",
    "POST /api/auth/verify/resend",
    "POST /api/auth/email/confirm",
    "POST /api/auth/sessions/revoke",
    "POST /api/users/me/email",
    "GET /api/auth/oauth/{provider_id}/start",
    "GET /api/auth/oauth/google/callback",
    "POST /api/auth/oauth/apple/callback",
    "POST /api/auth/oauth/link",
    "POST /api/auth/oauth/link/info",
    "GET /api/users/me/identities",
    "DELETE /api/users/me/identities/{provider}",
}


def _operations(modules_on: list[str]) -> set[str]:
    spec = create_app(modules=modules_on).openapi()
    return {f"{m.upper()} {p}" for p, ops in spec["paths"].items() for m in ops}


def test_off_mode_is_the_core_api_plus_the_module_list() -> None:
    assert _operations([]) == (
        CORE_OPERATIONS
        | OPS_OPERATIONS
        | ACCOUNT_OPERATIONS
        | DATA_OPERATIONS
        | NOTIFICATION_OPERATIONS
        | ONBOARDING_OPERATIONS
        | BILLING_OPERATIONS
        | {"GET /api/modules"}
    )


def test_off_mode_lists_no_modules() -> None:
    with TestClient(create_app(modules=[])) as c:
        r = c.get("/api/modules")
    assert r.status_code == 200
    assert r.json() == []


def test_off_mode_has_no_finance_routes() -> None:
    assert not any("/api/finances" in op for op in _operations([]))
    with TestClient(create_app(modules=[])) as c:
        assert c.get("/api/finances/items").status_code == 404
        assert c.get("/api/finances/assets").status_code == 404
        assert c.get("/api/finances/net-worth").status_code == 404


def test_enabled_module_is_mounted_and_listed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(modules.KNOWN_MODULES, "fake", "tests.unit.fake_module")
    with TestClient(create_app(modules=["fake"])) as c:
        assert c.get("/api/fake/ping").json() == {"pong": "yes"}
        assert c.get("/api/modules").json() == [{"id": "fake", "label": "Fake"}]


def test_a_broken_module_leaves_core_running(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(modules.KNOWN_MODULES, "boom", "tests.unit.does_not_exist")
    with TestClient(create_app(modules=["boom"])) as c:
        assert c.get("/api/health").status_code == 200
        assert c.get("/api/modules").json() == []


def test_off_mode_has_no_travelling_routes() -> None:
    assert not any("/api/travelling" in op for op in _operations([]))
    with TestClient(create_app(modules=[])) as c:
        assert c.get("/api/travelling/trips").status_code == 404
        assert c.get("/api/travelling/places?q=lis").status_code == 404


def test_trip_money_routes_belong_to_finances() -> None:
    assert not any("/api/finances" in op for op in _operations(["travelling"]))
    assert any(op.startswith("GET /api/finances/trips") for op in _operations(["finances"]))


def test_travelling_and_finances_run_together() -> None:
    ops = _operations(["finances", "travelling"])
    assert ops > CORE_OPERATIONS
    assert any(op.startswith("GET /api/travelling/") for op in ops)
    assert any(op.startswith("GET /api/finances/") for op in ops)
    with TestClient(create_app(modules=["finances", "travelling"])) as c:
        assert c.get("/api/modules").json() == [
            {"id": "finances", "label": "Finances"},
            {"id": "travelling", "label": "Travelling"},
        ]
