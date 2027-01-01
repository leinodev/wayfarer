import json
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from app.billing.stripe import FakeStripeClient, sign_payload
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BillingCounter, GoalStatus, Subscription, User
from tests.billing import events as ev
from tests.billing.conftest import WEBHOOK_SECRET
from tests.factories import (
    TEST_PASSWORD,
    make_artefact,
    make_artefact_file,
    make_goal,
    make_group,
    make_user,
)


def past_trial(db: Session, user: User) -> None:
    user.created_at = datetime.now(UTC) - timedelta(days=45)
    db.flush()


def post_event(client: TestClient, event: dict[str, Any], secret: str = WEBHOOK_SECRET) -> Any:
    body = json.dumps(event).encode()
    return client.post(
        "/api/billing/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "Stripe-Signature": sign_payload(body, secret, int(time.time())),
        },
    )


class TestStatus:
    def test_trial_status_and_offers(self, auth_client: TestClient, user: User) -> None:
        body = auth_client.get("/api/billing").json()
        assert body["enabled"] is True
        assert body["plan"] == "trial"
        assert body["trial_ends_at"].startswith(str((user.created_at + timedelta(days=30)).date()))
        assert body["limits"] == {"open_goals": None, "history_days": None, "storage_mb": 10240}
        assert body["usage"] == {"open_goals": 0, "storage_mb": 0}
        assert body["founder"] == {"remaining": 3, "available": True}
        assert body["prices"] == {
            "plus_monthly": "€5",
            "plus_yearly": "€39",
            "founder_lifetime": "€99",
        }
        assert body["has_customer"] is False
        assert body["status"] is None and body["cancel_at"] is None

    def test_free_limits_and_usage(self, auth_client: TestClient, db: Session, user: User) -> None:
        past_trial(db, user)
        make_goal(db, user)
        artefact = make_artefact(db, None, user=user)
        make_artefact_file(db, artefact, size_bytes=3 * 1024 * 1024)
        body = auth_client.get("/api/billing").json()
        assert body["plan"] == "free"
        assert body["limits"] == {"open_goals": 10, "history_days": 30, "storage_mb": 100}
        assert body["usage"] == {"open_goals": 1, "storage_mb": 3}

    def test_sold_out_founder_is_not_offered(self, auth_client: TestClient, db: Session) -> None:
        db.execute(BillingCounter.__table__.update().values(used=3))
        assert auth_client.get("/api/billing").json()["founder"] == {
            "remaining": 0,
            "available": False,
        }

    def test_needs_a_session(self, client: TestClient) -> None:
        assert client.get("/api/billing").status_code == 401


class TestCheckoutAndPortal:
    def test_checkout_returns_the_stripe_url(
        self, auth_client: TestClient, stripe: FakeStripeClient
    ) -> None:
        r = auth_client.post("/api/billing/checkout", json={"plan": "plus_monthly"})
        assert r.status_code == 200, r.text
        assert r.json() == {"url": "https://checkout.stripe.test/cs_test_1"}
        assert stripe.checkouts[0]["line_items"] == [{"price": "price_monthly", "quantity": 1}]

    def test_unknown_plan(self, auth_client: TestClient) -> None:
        r = auth_client.post("/api/billing/checkout", json={"plan": "free"})
        assert r.status_code == 422

    def test_sold_out(self, auth_client: TestClient, db: Session) -> None:
        db.execute(BillingCounter.__table__.update().values(used=3))
        r = auth_client.post("/api/billing/checkout", json={"plan": "founder_lifetime"})
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "sold_out"

    def test_already_plus(self, auth_client: TestClient, db: Session, user: User) -> None:
        db.add(
            Subscription(
                user_id=user.id,
                plan="plus_monthly",
                status="active",
                stripe_customer_id="cus_a",
                stripe_subscription_id="sub_a",
            )
        )
        db.flush()
        r = auth_client.post("/api/billing/checkout", json={"plan": "plus_yearly"})
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "already_plus"

    def test_portal_needs_a_customer(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        assert auth_client.post("/api/billing/portal").status_code == 404
        db.add(
            Subscription(
                user_id=user.id, plan="plus_monthly", status="active", stripe_customer_id="cus_b"
            )
        )
        db.flush()
        r = auth_client.post("/api/billing/portal")
        assert r.status_code == 200
        assert r.json() == {"url": "https://billing.stripe.test/session"}


class TestWebhook:
    def test_signed_events_change_the_plan(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        past_trial(db, user)
        auth_client.post("/api/billing/checkout", json={"plan": "plus_monthly"})
        sub = db.scalar(select(Subscription).where(Subscription.user_id == user.id))
        assert sub is not None and sub.stripe_customer_id
        now = datetime.now(UTC)
        created = ev.subscription(
            "customer.subscription.created",
            "sub_w",
            sub.stripe_customer_id,
            "active",
            "price_monthly",
            now,
            now + timedelta(days=30),
        )
        auth_client.cookies.clear()  # Stripe has no session
        assert post_event(auth_client, created).status_code == 200
        assert post_event(auth_client, created).status_code == 200  # a replay: still 200, no change
        db.refresh(sub)
        assert (sub.plan, sub.status) == ("plus_monthly", "active")

    def test_bad_signature(self, client: TestClient) -> None:
        r = post_event(
            client, ev.event("invoice.paid", {}, datetime.now(UTC)), secret="whsec_wrong"
        )
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "bad_signature"

    def test_missing_signature(self, client: TestClient) -> None:
        r = client.post(
            "/api/billing/webhook", content=b"{}", headers={"Content-Type": "application/json"}
        )
        assert r.status_code == 400


class TestLimitsInTheApi:
    def goal(self, client: TestClient, group_id: str, **kw: Any) -> Any:
        payload = {
            "group_id": group_id,
            "title": "One more",
            "kind": "target",
            "target_value": 5,
        } | kw
        return client.post("/api/goals", json=payload)

    def test_the_eleventh_goal_is_a_402(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        past_trial(db, user)
        group = make_group(db, user)
        for _ in range(10):
            make_goal(db, user, group)
        r = self.goal(auth_client, str(group.id))
        assert r.status_code == 402
        assert r.json()["error"] == {
            "code": "plan_limit",
            "message": "The Free plan has room for 10 open goals. "
            "Upgrade to Plus for unlimited goals.",
            "details": {"limit": "open_goals", "max": 10},
        }

    def test_subtasks_are_always_allowed(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        past_trial(db, user)
        group = make_group(db, user)
        goals = [make_goal(db, user, group) for _ in range(10)]
        r = self.goal(auth_client, str(group.id), parent_goal_id=str(goals[0].id))
        assert r.status_code == 201, r.text

    def test_reopening_beyond_the_limit(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        past_trial(db, user)
        group = make_group(db, user)
        for _ in range(10):
            make_goal(db, user, group)
        done = make_goal(db, user, group, status=GoalStatus.COMPLETED)
        r = auth_client.patch(f"/api/goals/{done.id}", json={"status": "active"})
        assert r.status_code == 402
        # Editing a goal that is already open is never limited.
        open_goal = make_goal(db, user, group)
        assert (
            auth_client.patch(f"/api/goals/{open_goal.id}", json={"title": "Renamed"}).status_code
            == 200
        )

    def test_promoting_a_subtask_counts(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        past_trial(db, user)
        group = make_group(db, user)
        goals = [make_goal(db, user, group) for _ in range(10)]
        child = make_goal(db, user, group, parent_goal_id=goals[0].id)
        r = auth_client.patch(f"/api/goals/{child.id}", json={"parent_goal_id": None})
        assert r.status_code == 402

    def test_storage_quota_on_upload(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        past_trial(db, user)
        artefact = make_artefact(db, None, user=user)
        make_artefact_file(db, artefact, size_bytes=100 * 1024 * 1024 - 1000)
        r = auth_client.post(
            f"/api/artefacts/{artefact.id}/files",
            json={"filename": "big.pdf", "content_type": "application/pdf", "size_bytes": 5000},
        )
        assert r.status_code == 402
        assert r.json()["error"]["details"] == {"limit": "storage", "max": 100}

    def test_insights_history_is_capped_not_refused(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        past_trial(db, user)
        body = auth_client.get("/api/insights?days=180").json()
        assert body["window_days"] == 30
        assert body["history_limit_days"] == 30

    def test_trial_insights_are_not_capped(self, auth_client: TestClient) -> None:
        body = auth_client.get("/api/insights?days=180").json()
        assert body["window_days"] == 180
        assert body["history_limit_days"] is None

    def test_templates_beyond_the_limit(self, client: TestClient, db: Session) -> None:
        user = make_user(db, onboarded_at=None)
        past_trial(db, user)
        group = make_group(db, user)
        for _ in range(9):
            make_goal(db, user, group)
        login = {"email": user.email, "password": TEST_PASSWORD}
        assert client.post("/api/auth/login", json=login).status_code == 200
        r = client.post(
            "/api/onboarding/complete",
            json={
                "areas": ["health"],
                "templates": ["sleep-better", "half-marathon"],
                "sample_data": False,
                "checkin_time": None,
                "email_reminder": False,
            },
        )
        assert r.status_code == 402
