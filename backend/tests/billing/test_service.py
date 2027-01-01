from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.billing import service
from app.billing.stripe import FakeStripeClient
from app.core.config import get_settings
from app.core.email import FakeSender
from app.core.email import deliver as deliver_email
from app.core.errors import PlanLimitError
from app.models import BillingCounter, BillingEvent, GoalStatus, Subscription, User
from tests.billing import events as ev
from tests.emails import queued_emails
from tests.factories import make_artefact, make_artefact_file, make_goal, make_group, make_user

NOW = datetime(2026, 12, 1, 12, tzinfo=UTC)


def aged(db: Session, days: int) -> User:
    """A user who signed up `days` ago."""
    user = make_user(db)
    user.created_at = NOW - timedelta(days=days)
    db.flush()
    return user


def subscribe(
    db: Session, user: User, plan: str = "plus_monthly", status: str = "active"
) -> Subscription:
    sub = Subscription(
        user_id=user.id,
        plan=plan,
        status=status,
        stripe_customer_id=f"cus_{user.id.hex[:8]}",
        stripe_subscription_id=None if plan == "founder_lifetime" else f"sub_{user.id.hex[:8]}",
        current_period_end=NOW + timedelta(days=20),
    )
    db.add(sub)
    db.flush()
    return sub


class TestEntitlements:
    def test_self_hosted_is_unlimited(self, db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(get_settings(), "billing", "off")
        limits = service.entitlements(db, aged(db, 400), NOW)
        assert (limits.plan, limits.open_goals, limits.history_days, limits.storage_bytes) == (
            "self_hosted",
            None,
            None,
            None,
        )

    def test_new_accounts_get_thirty_days_of_plus(self, db: Session) -> None:
        user = aged(db, 29)
        assert service.trial_end(user) == user.created_at + timedelta(days=30)
        limits = service.entitlements(db, user, NOW)
        assert limits.plan == "trial"
        assert limits.open_goals is None and limits.history_days is None

    def test_after_the_trial_free_limits_apply(self, db: Session) -> None:
        limits = service.entitlements(db, aged(db, 31), NOW)
        assert (limits.plan, limits.open_goals, limits.history_days) == ("free", 10, 30)
        assert limits.storage_bytes == 100 * 1024 * 1024

    def test_free_limits_are_settings(self, db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(get_settings(), "plan_free_open_goals", 3)
        assert service.entitlements(db, aged(db, 31), NOW).open_goals == 3

    @pytest.mark.parametrize("status", ["active", "trialing", "past_due"])
    def test_paying_subscriptions_are_plus(self, db: Session, status: str) -> None:
        user = aged(db, 90)
        subscribe(db, user, status=status)
        limits = service.entitlements(db, user, NOW)
        assert limits.plan == "plus"
        assert limits.open_goals is None
        assert limits.storage_bytes == 10240 * 1024 * 1024

    @pytest.mark.parametrize("status", ["canceled", "unpaid", "incomplete_expired", "paused"])
    def test_ended_subscriptions_fall_back_to_free(self, db: Session, status: str) -> None:
        user = aged(db, 90)
        subscribe(db, user, status=status)
        assert service.entitlements(db, user, NOW).plan == "free"

    def test_founders_are_plus_for_life(self, db: Session) -> None:
        user = aged(db, 900)
        subscribe(db, user, plan="founder_lifetime")
        assert service.entitlements(db, user, NOW).plan == "founder"


class TestLimits:
    def test_open_goal_slots_count_open_top_level_goals_only(self, db: Session) -> None:
        user = aged(db, 60)
        group = make_group(db, user)
        parent = make_goal(db, user, group)
        make_goal(db, user, group, parent_goal_id=parent.id)  # a subtask: not counted
        make_goal(db, user, group, status=GoalStatus.COMPLETED)
        make_goal(db, user, group, status=GoalStatus.PAUSED)
        demo = make_group(db, user, is_demo=True)
        make_goal(db, user, demo)  # sample data: not counted
        assert service.usage(db, user).open_goals == 2

    def test_the_eleventh_goal_needs_plus(self, db: Session) -> None:
        user = aged(db, 60)
        group = make_group(db, user)
        for _ in range(9):
            make_goal(db, user, group)
        service.require_goal_slot(db, user)  # the 10th fits
        make_goal(db, user, group)
        with pytest.raises(PlanLimitError) as info:
            service.require_goal_slot(db, user)
        assert info.value.status_code == 402
        assert info.value.code == "plan_limit"
        assert info.value.details == {"limit": "open_goals", "max": 10}

    def test_several_at_once(self, db: Session) -> None:
        user = aged(db, 60)
        group = make_group(db, user)
        for _ in range(8):
            make_goal(db, user, group)
        with pytest.raises(PlanLimitError):
            service.require_goal_slot(db, user, adding=3)

    def test_trial_users_are_not_limited(self, db: Session) -> None:
        user = make_user(db)  # signed up just now: the limit checks use the real clock
        group = make_group(db, user)
        for _ in range(12):
            make_goal(db, user, group)
        service.require_goal_slot(db, user)

    def test_storage_quota(self, db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(get_settings(), "plan_free_storage_mb", 1)
        user = aged(db, 60)
        artefact = make_artefact(db, None, user=user)
        make_artefact_file(db, artefact, size_bytes=800_000)
        service.require_storage(db, user, 200_000)
        with pytest.raises(PlanLimitError) as info:
            service.require_storage(db, user, 300_000)
        assert info.value.details == {"limit": "storage", "max": 1}

    def test_history_is_capped_on_free(self, db: Session) -> None:
        assert service.history_cap(db, aged(db, 60), 90) == (30, 30)
        assert service.history_cap(db, aged(db, 60), 30) == (30, None)
        assert service.history_cap(db, make_user(db), 365) == (365, None)  # trial (real clock)


class TestCheckout:
    def test_creates_the_customer_once_and_a_taxed_checkout(
        self, db: Session, stripe: FakeStripeClient
    ) -> None:
        user = aged(db, 60)
        url = service.start_checkout(db, user, "plus_yearly", NOW)
        assert url.startswith("https://checkout.stripe.test/")
        assert stripe.customers == {stripe.checkouts[0]["customer"]: (user.email, str(user.id))}
        params = stripe.checkouts[0]
        assert params["mode"] == "subscription"
        assert params["line_items"] == [{"price": "price_yearly", "quantity": 1}]
        assert params["client_reference_id"] == str(user.id)
        assert params["automatic_tax"] == {"enabled": True}
        assert params["tax_id_collection"] == {"enabled": True}
        assert params["customer_update"] == {"address": "auto", "name": "auto"}
        assert params["consent_collection"] == {"terms_of_service": "required"}
        assert "withdrawal" in params["custom_text"]["terms_of_service_acceptance"]["message"]
        assert params["success_url"].endswith("/settings?billing=success#plan")
        assert "trial_end" not in params.get("subscription_data", {})

        service.start_checkout(db, user, "plus_monthly", NOW)
        assert len(stripe.customers) == 1  # reused

    def test_the_rest_of_the_free_trial_carries_over(
        self, db: Session, stripe: FakeStripeClient
    ) -> None:
        user = aged(db, 10)
        service.start_checkout(db, user, "plus_monthly", NOW)
        trial_end = stripe.checkouts[0]["subscription_data"]["trial_end"]
        assert trial_end == int(service.trial_end(user).timestamp())

    def test_less_than_two_days_left_is_not_carried(
        self, db: Session, stripe: FakeStripeClient
    ) -> None:
        user = aged(db, 29)
        service.start_checkout(db, user, "plus_monthly", NOW)
        assert "trial_end" not in stripe.checkouts[0]["subscription_data"]

    def test_founder_is_a_one_time_payment(self, db: Session, stripe: FakeStripeClient) -> None:
        service.start_checkout(db, aged(db, 60), "founder_lifetime", NOW)
        params = stripe.checkouts[0]
        assert params["mode"] == "payment"
        assert params["line_items"] == [{"price": "price_founder", "quantity": 1}]
        assert params["metadata"] == {"plan": "founder_lifetime"}
        assert "subscription_data" not in params

    def test_founder_sells_out(self, db: Session) -> None:
        db.execute(BillingCounter.__table__.update().values(used=3))
        assert service.founder_remaining(db) == 0
        with pytest.raises(service.SoldOutError):
            service.start_checkout(db, aged(db, 60), "founder_lifetime", NOW)

    def test_plus_users_cannot_buy_plus_again(self, db: Session) -> None:
        user = aged(db, 60)
        subscribe(db, user)
        with pytest.raises(service.AlreadyPlusError):
            service.start_checkout(db, user, "plus_yearly", NOW)

    def test_plus_users_may_switch_to_founder(self, db: Session) -> None:
        user = aged(db, 60)
        subscribe(db, user)
        assert service.start_checkout(db, user, "founder_lifetime", NOW)

    def test_portal(self, db: Session, stripe: FakeStripeClient) -> None:
        user = aged(db, 60)
        with pytest.raises(service.NoCustomerError):
            service.portal_url(db, user)
        sub = subscribe(db, user)
        assert service.portal_url(db, user) == "https://billing.stripe.test/session"
        assert stripe.portals == [
            (sub.stripe_customer_id, get_settings().public_base_url + "/settings#plan")
        ]


class TestWebhooks:
    def checkout(self, db: Session, user: User) -> str:
        service.start_checkout(db, user, "plus_monthly", NOW)
        sub = db.scalar(select(Subscription).where(Subscription.user_id == user.id))
        assert sub and sub.stripe_customer_id
        return sub.stripe_customer_id

    def test_trial_to_paid(self, db: Session) -> None:
        user = aged(db, 40)
        customer = self.checkout(db, user)
        assert service.handle_event(
            db, ev.checkout_completed(user.id, customer, "plus_monthly", NOW, "sub_1")
        )
        service.handle_event(
            db,
            ev.subscription(
                "customer.subscription.created",
                "sub_1",
                customer,
                "active",
                "price_monthly",
                NOW,
                NOW + timedelta(days=30),
            ),
        )
        sub = db.scalar(select(Subscription).where(Subscription.user_id == user.id))
        assert sub is not None
        assert (sub.plan, sub.status, sub.stripe_subscription_id) == (
            "plus_monthly",
            "active",
            "sub_1",
        )
        assert sub.current_period_end == NOW + timedelta(days=30)
        assert service.entitlements(db, user, NOW).plan == "plus"

    def test_period_end_on_the_item_for_newer_api_versions(self, db: Session) -> None:
        user = aged(db, 40)
        customer = self.checkout(db, user)
        end = NOW + timedelta(days=365)
        service.handle_event(
            db,
            ev.subscription(
                "customer.subscription.created",
                "sub_9",
                customer,
                "active",
                "price_yearly",
                NOW,
                end,
                period_end_on_item=True,
            ),
        )
        sub = db.scalar(select(Subscription).where(Subscription.user_id == user.id))
        assert sub is not None and (sub.plan, sub.current_period_end) == ("plus_yearly", end)

    def test_replays_are_no_ops(self, db: Session) -> None:
        user = aged(db, 40)
        customer = self.checkout(db, user)
        created = ev.subscription(
            "customer.subscription.created",
            "sub_1",
            customer,
            "active",
            "price_monthly",
            NOW,
            NOW + timedelta(days=30),
        )
        assert service.handle_event(db, created) is True
        cancelled = ev.subscription(
            "customer.subscription.deleted",
            "sub_1",
            customer,
            "canceled",
            "price_monthly",
            NOW + timedelta(minutes=5),
            NOW + timedelta(days=30),
        )
        service.handle_event(db, cancelled)
        assert service.handle_event(db, created) is False  # same event id: nothing happens
        sub = db.scalar(select(Subscription).where(Subscription.user_id == user.id))
        assert sub is not None and sub.status == "canceled"
        assert db.scalar(select(func.count()).select_from(BillingEvent)) == 2

    def test_out_of_order_updates_are_ignored(self, db: Session) -> None:
        user = aged(db, 40)
        customer = self.checkout(db, user)
        newer = ev.subscription(
            "customer.subscription.updated",
            "sub_1",
            customer,
            "past_due",
            "price_monthly",
            NOW + timedelta(hours=1),
            NOW + timedelta(days=30),
        )
        older = ev.subscription(
            "customer.subscription.created",
            "sub_1",
            customer,
            "active",
            "price_monthly",
            NOW,
            NOW + timedelta(days=30),
        )
        service.handle_event(db, newer)
        service.handle_event(db, older)
        sub = db.scalar(select(Subscription).where(Subscription.user_id == user.id))
        assert sub is not None and sub.status == "past_due"

    def test_cancellation_ends_plus(self, db: Session) -> None:
        user = aged(db, 40)
        customer = self.checkout(db, user)
        cancel_at = NOW + timedelta(days=10)
        service.handle_event(
            db,
            ev.subscription(
                "customer.subscription.updated",
                "sub_1",
                customer,
                "active",
                "price_monthly",
                NOW,
                cancel_at,
                cancel_at=cancel_at,
            ),
        )
        sub = db.scalar(select(Subscription).where(Subscription.user_id == user.id))
        assert sub is not None and sub.cancel_at == cancel_at
        assert service.entitlements(db, user, NOW).plan == "plus"  # until the period ends
        service.handle_event(
            db,
            ev.subscription(
                "customer.subscription.deleted",
                "sub_1",
                customer,
                "canceled",
                "price_monthly",
                NOW + timedelta(days=10),
                cancel_at,
            ),
        )
        assert service.entitlements(db, user, NOW + timedelta(days=11)).plan == "free"

    def test_failed_payment_sends_a_dunning_email_without_amounts(
        self, db: Session, outbox: FakeSender
    ) -> None:
        user = aged(db, 40)
        customer = self.checkout(db, user)
        service.handle_event(db, ev.invoice("invoice.payment_failed", customer, "sub_1", NOW))
        [email] = queued_emails(db)
        assert (email["to"], email["template"]) == (user.email, "payment_failed")
        deliver_email(db, email)
        [msg] = outbox.sent
        assert "payment" in msg.subject.lower()
        assert "/settings#plan" in msg.text
        assert "500" not in msg.text and "5.00" not in msg.text

    def test_founder_purchase_is_granted_and_counted(
        self, db: Session, stripe: FakeStripeClient
    ) -> None:
        user = aged(db, 40)
        service.start_checkout(db, user, "founder_lifetime", NOW)
        customer = stripe.checkouts[0]["customer"]
        service.handle_event(db, ev.checkout_completed(user.id, customer, "founder_lifetime", NOW))
        assert service.entitlements(db, user, NOW).plan == "founder"
        assert service.founder_remaining(db) == 2

    def test_founder_replaces_a_running_subscription(
        self, db: Session, stripe: FakeStripeClient
    ) -> None:
        user = aged(db, 40)
        sub = subscribe(db, user)
        sub_id = sub.stripe_subscription_id
        assert sub.stripe_customer_id
        service.handle_event(
            db, ev.checkout_completed(user.id, sub.stripe_customer_id, "founder_lifetime", NOW)
        )
        assert stripe.cancelled == [sub_id]
        db.refresh(sub)
        assert (sub.plan, sub.status, sub.stripe_subscription_id) == (
            "founder_lifetime",
            "active",
            None,
        )
        # The cancellation webhook that follows must not undo the founder plan.
        service.handle_event(
            db,
            ev.subscription(
                "customer.subscription.deleted",
                str(sub_id),
                sub.stripe_customer_id,
                "canceled",
                "price_monthly",
                NOW + timedelta(minutes=1),
                NOW,
            ),
        )
        assert service.entitlements(db, user, NOW).plan == "founder"

    def test_a_paid_founder_purchase_is_honoured_even_if_the_last_seat_just_went(
        self, db: Session
    ) -> None:
        db.execute(BillingCounter.__table__.update().values(used=3))
        user = aged(db, 40)
        service.handle_event(
            db, ev.checkout_completed(user.id, "cus_late", "founder_lifetime", NOW)
        )
        assert service.entitlements(db, user, NOW).plan == "founder"

    def test_unknown_customers_and_event_types_are_acknowledged(self, db: Session) -> None:
        assert (
            service.handle_event(db, ev.invoice("invoice.paid", "cus_nobody", "sub_x", NOW)) is True
        )
        assert service.handle_event(db, ev.event("charge.refunded", {"id": "ch_1"}, NOW)) is True


class TestAccountDeletion:
    def test_scheduling_deletion_stops_renewal(self, db: Session, stripe: FakeStripeClient) -> None:
        user = aged(db, 60)
        sub = subscribe(db, user)
        service.on_deletion_scheduled(db, user)
        assert stripe.cancel_at_period_end == [(sub.stripe_subscription_id, True)]

    def test_purge_deletes_the_stripe_customer(self, db: Session, stripe: FakeStripeClient) -> None:
        user = aged(db, 60)
        sub = subscribe(db, user)
        service.on_purge(db, user)
        assert stripe.deleted_customers == [sub.stripe_customer_id]

    def test_nothing_to_do_without_a_customer(self, db: Session, stripe: FakeStripeClient) -> None:
        user = aged(db, 60)
        service.on_deletion_scheduled(db, user)
        service.on_purge(db, user)
        assert stripe.cancel_at_period_end == [] and stripe.deleted_customers == []
