"""Billing on, against an in-memory Stripe. Every other test runs with BILLING=off."""

from collections.abc import Iterator

import pytest

from app.billing.stripe import FakeStripeClient, set_stripe
from app.core.config import get_settings

WEBHOOK_SECRET = "whsec_test"  # noqa: S105
PRICES = {
    "plus_monthly": "price_monthly",
    "plus_yearly": "price_yearly",
    "founder_lifetime": "price_founder",
}


@pytest.fixture(autouse=True)
def stripe(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeStripeClient]:
    settings = get_settings()
    monkeypatch.setattr(settings, "billing", "stripe")
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_x")
    monkeypatch.setattr(settings, "stripe_webhook_secret", WEBHOOK_SECRET)
    monkeypatch.setattr(settings, "stripe_price_plus_monthly", PRICES["plus_monthly"])
    monkeypatch.setattr(settings, "stripe_price_plus_yearly", PRICES["plus_yearly"])
    monkeypatch.setattr(settings, "stripe_price_founder", PRICES["founder_lifetime"])
    monkeypatch.setattr(settings, "founder_seats", 3)
    fake = FakeStripeClient()
    set_stripe(fake)
    yield fake
    set_stripe(None)
