"""BILLING=off (self-hosting and every other test): unlimited, no billing endpoints."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User
from tests.factories import make_goal, make_group


def test_status_says_off_and_nothing_else(auth_client: TestClient) -> None:
    assert auth_client.get("/api/billing").json() == {"enabled": False}


@pytest.mark.parametrize(
    ("path", "body"),
    [("/api/billing/checkout", {"plan": "plus_monthly"}), ("/api/billing/portal", None)],
)
def test_billing_actions_do_not_exist(auth_client: TestClient, path: str, body: object) -> None:
    assert auth_client.post(path, json=body).status_code == 404


def test_webhook_does_not_exist(client: TestClient) -> None:
    r = client.post(
        "/api/billing/webhook", content=b"{}", headers={"Content-Type": "application/json"}
    )
    assert r.status_code == 404


def test_no_limits(auth_client: TestClient, db: Session, user: User) -> None:
    user.created_at = datetime.now(UTC) - timedelta(days=400)
    group = make_group(db, user)
    for _ in range(12):
        make_goal(db, user, group)
    r = auth_client.post(
        "/api/goals",
        json={
            "group_id": str(group.id),
            "title": "Thirteenth",
            "kind": "target",
            "target_value": 1,
        },
    )
    assert r.status_code == 201
    body = auth_client.get("/api/insights?days=365").json()
    assert (body["window_days"], body["history_limit_days"]) == (365, None)
