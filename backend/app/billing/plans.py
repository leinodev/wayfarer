"""What each plan allows. The numbers are settings so they can change without a release."""

from dataclasses import dataclass
from typing import Literal

from app.core.config import Settings

#: What a Stripe purchase is for.
PaidPlan = Literal["plus_monthly", "plus_yearly", "founder_lifetime"]
PAID_PLANS: tuple[PaidPlan, ...] = ("plus_monthly", "plus_yearly", "founder_lifetime")
#: What the account has right now.
EffectivePlan = Literal["self_hosted", "trial", "free", "plus", "founder"]

#: Shown in the app; Stripe holds the real prices (and adds VAT where it applies).
PRICES: dict[PaidPlan, str] = {
    "plus_monthly": "€5",
    "plus_yearly": "€39",
    "founder_lifetime": "€99",
}

#: Stripe subscription statuses that still give Plus. past_due: Stripe is retrying the card.
PAYING_STATUSES = frozenset({"active", "trialing", "past_due"})

MB = 1024 * 1024


@dataclass(frozen=True)
class Limits:
    """None means unlimited."""

    plan: EffectivePlan
    open_goals: int | None
    history_days: int | None
    storage_bytes: int | None


UNLIMITED = Limits("self_hosted", None, None, None)


def free_limits(settings: Settings) -> Limits:
    return Limits(
        "free",
        settings.plan_free_open_goals,
        settings.plan_free_history_days,
        settings.plan_free_storage_mb * MB,
    )


def plus_limits(settings: Settings, plan: EffectivePlan) -> Limits:
    return Limits(plan, None, None, settings.plan_plus_storage_mb * MB)


def price_id(settings: Settings, plan: PaidPlan) -> str:
    return {
        "plus_monthly": settings.stripe_price_plus_monthly,
        "plus_yearly": settings.stripe_price_plus_yearly,
        "founder_lifetime": settings.stripe_price_founder,
    }[plan]


def plan_for_price(settings: Settings, price: str) -> PaidPlan | None:
    for plan in PAID_PLANS:
        if price and price_id(settings, plan) == price:
            return plan
    return None
