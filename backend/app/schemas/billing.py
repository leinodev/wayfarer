from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.billing.plans import EffectivePlan, PaidPlan
from app.schemas.common import OUT_CONFIG


class BillingOffOut(BaseModel):
    """Self-hosted: no plans, no limits, no billing UI."""

    model_config = OUT_CONFIG

    enabled: Literal[False] = False


class LimitsOut(BaseModel):
    model_config = OUT_CONFIG

    #: None: unlimited.
    open_goals: int | None
    history_days: int | None
    storage_mb: int | None


class UsageOut(BaseModel):
    model_config = OUT_CONFIG

    open_goals: int
    storage_mb: int


class FounderOut(BaseModel):
    model_config = OUT_CONFIG

    remaining: int
    available: bool


class PricesOut(BaseModel):
    model_config = OUT_CONFIG

    plus_monthly: str
    plus_yearly: str
    founder_lifetime: str


class BillingOut(BaseModel):
    model_config = OUT_CONFIG

    enabled: Literal[True] = True
    plan: EffectivePlan
    #: Stripe's subscription status (past_due: the last payment failed); None without one.
    status: str | None
    trial_ends_at: datetime
    current_period_end: datetime | None
    cancel_at: datetime | None
    limits: LimitsOut
    usage: UsageOut
    founder: FounderOut
    prices: PricesOut
    has_customer: bool


class CheckoutIn(BaseModel):
    plan: PaidPlan


class RedirectOut(BaseModel):
    url: str
