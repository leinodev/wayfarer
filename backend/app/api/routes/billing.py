"""Plans and payments (BILLING=stripe). With billing off only GET answers, saying so."""

import logging
import math
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request

from app.api.deps import DbDep, UserDep
from app.billing import service
from app.billing.plans import MB, PRICES
from app.billing.stripe import SignatureError, StripeError, verify_signature
from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError
from app.schemas.billing import (
    BillingOffOut,
    BillingOut,
    CheckoutIn,
    FounderOut,
    LimitsOut,
    PricesOut,
    RedirectOut,
    UsageOut,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/billing", tags=["billing"])


class BadSignatureError(AppError):
    status_code, code = 400, "bad_signature"


class PaymentProviderError(AppError):
    status_code, code = 502, "payment_provider_error"


def _require_enabled() -> None:
    if not service.enabled():
        raise NotFoundError("Not found")


def _mb(value: int | None) -> int | None:
    return None if value is None else math.ceil(value / MB)


@router.get("", response_model=BillingOut | BillingOffOut)
def get_billing(db: DbDep, user: UserDep) -> BillingOut | BillingOffOut:
    if not service.enabled():
        return BillingOffOut()
    limits = service.entitlements(db, user)
    used = service.usage(db, user)
    sub = service.subscription_for(db, user)
    remaining = service.founder_remaining(db)
    return BillingOut(
        plan=limits.plan,
        status=sub.status if sub else None,
        trial_ends_at=service.trial_end(user),
        current_period_end=sub.current_period_end if sub else None,
        cancel_at=sub.cancel_at if sub else None,
        limits=LimitsOut(
            open_goals=limits.open_goals,
            history_days=limits.history_days,
            storage_mb=_mb(limits.storage_bytes),
        ),
        usage=UsageOut(open_goals=used.open_goals, storage_mb=_mb(used.storage_bytes) or 0),
        founder=FounderOut(remaining=remaining, available=remaining > 0),
        prices=PricesOut(**PRICES),
        has_customer=bool(sub and sub.stripe_customer_id),
    )


@router.post("/checkout", response_model=RedirectOut)
def checkout(body: CheckoutIn, db: DbDep, user: UserDep) -> RedirectOut:
    _require_enabled()
    try:
        return RedirectOut(url=service.start_checkout(db, user, body.plan))
    except StripeError as exc:
        logger.error("checkout_failed", extra={"status": exc.status, "code": exc.code})
        raise PaymentProviderError("Payments are unavailable right now. Try again soon.") from exc


@router.post("/portal", response_model=RedirectOut)
def portal(db: DbDep, user: UserDep) -> RedirectOut:
    _require_enabled()
    try:
        return RedirectOut(url=service.portal_url(db, user))
    except StripeError as exc:
        logger.error("portal_failed", extra={"status": exc.status, "code": exc.code})
        raise PaymentProviderError("Billing is unavailable right now. Try again soon.") from exc


async def _raw_body(request: Request) -> bytes:
    return await request.body()


@router.post("/webhook", status_code=200)
def webhook(
    db: DbDep,
    body: Annotated[bytes, Depends(_raw_body)],
    stripe_signature: Annotated[str, Header()] = "",
) -> dict[str, bool]:
    """Stripe's events. No session: the signature is the authentication."""
    _require_enabled()
    try:
        event = verify_signature(body, stripe_signature, get_settings().stripe_webhook_secret)
    except SignatureError as exc:
        logger.warning("webhook_bad_signature")
        raise BadSignatureError("Invalid signature") from exc
    return {"handled": service.handle_event(db, event)}
