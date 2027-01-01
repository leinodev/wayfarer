"""Entitlements, checkout and Stripe webhooks.

The plan an account has right now, in order: founder (paid once), Plus (a paying Stripe
subscription, including past_due while Stripe retries the card), the trial (the first
BILLING_TRIAL_DAYS after sign-up, no card), else Free. With BILLING=off every account is
unlimited and nothing here talks to Stripe.

A downgrade never deletes anything: limits only stop new open goals, reopening, new uploads
and analysis beyond the Free history window.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.billing.plans import (
    MB,
    PAYING_STATUSES,
    UNLIMITED,
    EffectivePlan,
    Limits,
    PaidPlan,
    free_limits,
    plan_for_price,
    plus_limits,
    price_id,
)
from app.billing.stripe import StripeError, get_stripe
from app.core.config import get_settings
from app.core.email import send_email
from app.core.errors import ConflictError, NotFoundError, PlanLimitError
from app.models import (
    OPEN_STATUSES,
    ArtefactFile,
    BillingCounter,
    BillingEvent,
    Goal,
    GoalGroup,
    Subscription,
    User,
)

logger = logging.getLogger(__name__)

PLUS_PLANS = frozenset({"plus_monthly", "plus_yearly"})
FOUNDER = "founder_lifetime"
#: Stripe only accepts a subscription trial_end at least 48 hours ahead.
MIN_TRIAL_CARRY = timedelta(hours=48)


class SoldOutError(ConflictError):
    code = "sold_out"


class AlreadyPlusError(ConflictError):
    code = "already_plus"


class NoCustomerError(NotFoundError):
    pass


def enabled() -> bool:
    return get_settings().billing == "stripe"


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(UTC)


def _ts(value: Any) -> datetime | None:
    return datetime.fromtimestamp(int(value), UTC) if value else None


def trial_end(user: User) -> datetime:
    return user.created_at + timedelta(days=get_settings().billing_trial_days)


def subscription_for(db: Session, user: User) -> Subscription | None:
    return db.scalar(select(Subscription).where(Subscription.user_id == user.id))


def effective_plan(db: Session, user: User, now: datetime | None = None) -> EffectivePlan:
    if not enabled():
        return "self_hosted"
    sub = subscription_for(db, user)
    if sub is not None and sub.plan == FOUNDER and sub.status == "active":
        return "founder"
    if sub is not None and sub.plan in PLUS_PLANS and sub.status in PAYING_STATUSES:
        return "plus"
    if _now(now) < trial_end(user):
        return "trial"
    return "free"


def entitlements(db: Session, user: User, now: datetime | None = None) -> Limits:
    plan = effective_plan(db, user, now)
    if plan == "self_hosted":
        return UNLIMITED
    if plan == "free":
        return free_limits(get_settings())
    return plus_limits(get_settings(), plan)


@dataclass(frozen=True)
class Usage:
    open_goals: int
    storage_bytes: int


def usage(db: Session, user: User) -> Usage:
    """Open top-level goals outside sample topics, and bytes of files (uploads in progress too)."""
    open_goals = db.scalar(
        select(func.count())
        .select_from(Goal)
        .join(GoalGroup, GoalGroup.id == Goal.group_id)
        .where(
            Goal.user_id == user.id,
            Goal.parent_goal_id.is_(None),
            Goal.status.in_(OPEN_STATUSES),
            GoalGroup.is_demo.is_(False),
        )
    )
    storage = db.scalar(
        select(func.coalesce(func.sum(ArtefactFile.size_bytes), 0)).where(
            ArtefactFile.user_id == user.id
        )
    )
    return Usage(int(open_goals or 0), int(storage or 0))


def require_goal_slot(db: Session, user: User, adding: int = 1) -> None:
    """Raise PlanLimitError if `adding` more open top-level goals would pass the plan's limit."""
    limit = entitlements(db, user).open_goals
    if limit is None or usage(db, user).open_goals + adding <= limit:
        return
    raise PlanLimitError(
        f"The Free plan has room for {limit} open goals. Upgrade to Plus for unlimited goals.",
        details={"limit": "open_goals", "max": limit},
    )


def require_storage(db: Session, user: User, size: int) -> None:
    limits = entitlements(db, user)
    quota = limits.storage_bytes
    if quota is None or usage(db, user).storage_bytes + size <= quota:
        return
    mb = quota // MB
    message = (
        f"The Free plan has room for {mb} MB of files. Upgrade to Plus for more space."
        if limits.plan == "free"
        else f"You've used your {mb} MB of file space. Delete some files to upload more."
    )
    raise PlanLimitError(message, details={"limit": "storage", "max": mb})


def history_cap(db: Session, user: User, days: int) -> tuple[int, int | None]:
    """(days to analyze, the plan's limit if it shortened the window)."""
    limit = entitlements(db, user).history_days
    if limit is not None and days > limit:
        return limit, limit
    return days, None


# --- Checkout and portal -------------------------------------------------------------------


def _founder_counter(db: Session) -> BillingCounter:
    counter = db.scalar(
        select(BillingCounter).where(BillingCounter.name == "founder").with_for_update()
    )
    if counter is None:  # never: migration 0013 inserts it
        raise RuntimeError("billing_counters has no founder row")
    return counter


def founder_remaining(db: Session) -> int:
    used = db.scalar(select(BillingCounter.used).where(BillingCounter.name == "founder")) or 0
    return max(0, get_settings().founder_seats - used)


def _row(db: Session, user: User) -> Subscription:
    sub = subscription_for(db, user)
    if sub is None:
        sub = Subscription(user_id=user.id, plan="free")
        db.add(sub)
        db.flush()
    return sub


def _withdrawal_text(base: str) -> str:
    return (
        f"I agree to the [Terms]({base}/terms) and ask for Plus to start right away. "
        "I understand that I lose my 14-day right of withdrawal once it has started."
    )


def start_checkout(db: Session, user: User, plan: PaidPlan, now: datetime | None = None) -> str:
    """Create a Stripe Checkout session and return its URL."""
    now = _now(now)
    settings = get_settings()
    current = effective_plan(db, user, now)
    if current == "founder" or (current == "plus" and plan != FOUNDER):
        raise AlreadyPlusError("You already have Plus")
    if plan == FOUNDER and _founder_counter(db).used >= settings.founder_seats:
        raise SoldOutError("Founder seats are sold out")

    sub = _row(db, user)
    if not sub.stripe_customer_id:
        sub.stripe_customer_id = get_stripe().create_customer(user.email, str(user.id))
        db.flush()
    base = settings.public_base_url
    params: dict[str, Any] = {
        "mode": "payment" if plan == FOUNDER else "subscription",
        "customer": sub.stripe_customer_id,
        "client_reference_id": str(user.id),
        "line_items": [{"price": price_id(settings, plan), "quantity": 1}],
        "metadata": {"plan": plan},
        "success_url": f"{base}/settings?billing=success#plan",
        "cancel_url": f"{base}/settings?billing=cancelled#plan",
        "automatic_tax": {"enabled": True},
        "tax_id_collection": {"enabled": True},
        "customer_update": {"address": "auto", "name": "auto"},
        "consent_collection": {"terms_of_service": "required"},
        "custom_text": {"terms_of_service_acceptance": {"message": _withdrawal_text(base)}},
    }
    if plan == FOUNDER:
        params["invoice_creation"] = {"enabled": True}
    else:
        data: dict[str, Any] = {"metadata": {"user_id": str(user.id)}}
        left = trial_end(user) - now
        if left >= MIN_TRIAL_CARRY:
            data["trial_end"] = int(trial_end(user).timestamp())
        params["subscription_data"] = data
    session = get_stripe().create_checkout(params, f"checkout-{user.id}-{uuid.uuid4()}")
    logger.info("checkout_started", extra={"user_id": str(user.id), "plan": plan})
    return str(session["url"])


def portal_url(db: Session, user: User) -> str:
    sub = subscription_for(db, user)
    if sub is None or not sub.stripe_customer_id:
        raise NoCustomerError("No billing account yet")
    return get_stripe().create_portal(
        sub.stripe_customer_id, f"{get_settings().public_base_url}/settings#plan"
    )


# --- Webhooks ------------------------------------------------------------------------------


def _by_customer(db: Session, customer: Any) -> Subscription | None:
    if not customer:
        return None
    return db.scalar(select(Subscription).where(Subscription.stripe_customer_id == str(customer)))


def _user_from(db: Session, value: Any) -> User | None:
    try:
        return db.get(User, uuid.UUID(str(value))) if value else None
    except ValueError:
        return None


def _grant_founder(db: Session, sub: Subscription) -> None:
    counter = _founder_counter(db)
    counter.used += 1
    if counter.used > get_settings().founder_seats:
        # Paid after the last seat went (a race at checkout): honoured, never refused.
        logger.warning("founder_oversold", extra={"used": counter.used})
    running = sub.stripe_subscription_id
    if running and sub.plan in PLUS_PLANS and sub.status != "canceled":
        try:
            get_stripe().cancel_subscription(running)
        except StripeError as exc:
            logger.error(
                "founder_cancel_failed",
                extra={"user_id": str(sub.user_id), "status": exc.status, "code": exc.code},
            )
    sub.plan, sub.status = FOUNDER, "active"
    sub.stripe_subscription_id = None
    sub.current_period_end = sub.cancel_at = None
    logger.info("founder_granted", extra={"user_id": str(sub.user_id)})


def _checkout_completed(db: Session, obj: dict[str, Any], created: datetime) -> None:
    sub = _by_customer(db, obj.get("customer"))
    if sub is None:
        user = _user_from(db, obj.get("client_reference_id"))
        if user is None:
            logger.warning("billing_unknown_checkout")
            return
        sub = _row(db, user)
        sub.stripe_customer_id = sub.stripe_customer_id or obj.get("customer")
    plan = (obj.get("metadata") or {}).get("plan")
    if plan == FOUNDER:
        if obj.get("payment_status") == "paid" and sub.plan != FOUNDER:
            _grant_founder(db, sub)
    elif obj.get("subscription") and sub.plan != FOUNDER:
        sub.stripe_subscription_id = str(obj["subscription"])
    db.flush()


def _subscription_changed(
    db: Session, obj: dict[str, Any], created: datetime, deleted: bool
) -> None:
    sub = db.scalar(select(Subscription).where(Subscription.stripe_subscription_id == obj["id"]))
    sub = sub or _by_customer(db, obj.get("customer"))
    if sub is None:
        user = _user_from(db, (obj.get("metadata") or {}).get("user_id"))
        if user is None:
            logger.warning("billing_unknown_subscription")
            return
        sub = _row(db, user)
        sub.stripe_customer_id = sub.stripe_customer_id or obj.get("customer")
    if sub.plan == FOUNDER:
        return  # a replaced subscription winding down
    if sub.last_event_at is not None and created < sub.last_event_at:
        return  # out of order: a newer state is already applied
    items = (obj.get("items") or {}).get("data") or [{}]
    plan = plan_for_price(get_settings(), str((items[0].get("price") or {}).get("id", "")))
    period_end = _ts(obj.get("current_period_end") or items[0].get("current_period_end"))
    sub.stripe_subscription_id = obj["id"]
    sub.status = "canceled" if deleted else str(obj.get("status"))
    sub.plan = plan or sub.plan
    sub.current_period_end = period_end
    sub.cancel_at = _ts(obj.get("cancel_at")) or (
        period_end if obj.get("cancel_at_period_end") else None
    )
    sub.last_event_at = created
    db.flush()
    logger.info(
        "subscription_changed",
        extra={"user_id": str(sub.user_id), "plan": sub.plan, "status": sub.status},
    )


def _payment_failed(db: Session, obj: dict[str, Any], created: datetime) -> None:
    sub = _by_customer(db, obj.get("customer"))
    user = db.get(User, sub.user_id) if sub else None
    if user is None:
        return
    send_email(
        db,
        user.email,
        "payment_failed",
        {"name": user.display_name, "link": f"{get_settings().public_base_url}/settings#plan"},
    )
    logger.info("payment_failed", extra={"user_id": str(user.id)})


def handle_event(db: Session, event: dict[str, Any]) -> bool:
    """Apply a verified Stripe event once. False: it was handled before (a replay)."""
    inserted = db.execute(
        insert(BillingEvent)
        .values(id=str(event["id"]), type=str(event.get("type", ""))[:128])
        .on_conflict_do_nothing()
        .returning(BillingEvent.id)
    ).first()
    if inserted is None:
        return False
    kind = event.get("type")
    obj = (event.get("data") or {}).get("object") or {}
    created = _ts(event.get("created")) or datetime.now(UTC)
    if kind == "checkout.session.completed":
        _checkout_completed(db, obj, created)
    elif kind in ("customer.subscription.created", "customer.subscription.updated"):
        _subscription_changed(db, obj, created, deleted=False)
    elif kind == "customer.subscription.deleted":
        _subscription_changed(db, obj, created, deleted=True)
    elif kind == "invoice.payment_failed":
        _payment_failed(db, obj, created)
    logger.info("billing_event", extra={"type": kind})
    return True


# --- Account deletion ----------------------------------------------------------------------


def on_deletion_scheduled(db: Session, user: User) -> None:
    """Nobody is charged again after asking to delete their account."""
    if not enabled():
        return
    sub = subscription_for(db, user)
    if sub is None or not sub.stripe_subscription_id or sub.status not in PAYING_STATUSES:
        return
    try:
        get_stripe().set_cancel_at_period_end(sub.stripe_subscription_id, True)
    except StripeError as exc:
        logger.error(
            "billing_cancel_failed",
            extra={"user_id": str(user.id), "status": exc.status, "code": exc.code},
        )


def on_purge(db: Session, user: User) -> None:
    """Delete the Stripe customer (this also cancels anything still running)."""
    if not enabled():
        return
    sub = subscription_for(db, user)
    if sub is None or not sub.stripe_customer_id:
        return
    try:
        get_stripe().delete_customer(sub.stripe_customer_id)
    except StripeError as exc:
        logger.error(
            "billing_customer_delete_failed",
            extra={"user_id": str(user.id), "status": exc.status, "code": exc.code},
        )
