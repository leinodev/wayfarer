"""Stripe event payloads, shaped like the real ones (only the fields Wayfarer reads)."""

import itertools
import uuid
from datetime import datetime
from typing import Any

_ids = itertools.count(1)


def event(
    kind: str, obj: dict[str, Any], created: datetime, event_id: str | None = None
) -> dict[str, Any]:
    return {
        "id": event_id or f"evt_{next(_ids)}",
        "object": "event",
        "type": kind,
        "created": int(created.timestamp()),
        "data": {"object": obj},
    }


def checkout_completed(
    user_id: uuid.UUID, customer: str, plan: str, created: datetime, subscription: str | None = None
) -> dict[str, Any]:
    founder = plan == "founder_lifetime"
    return event(
        "checkout.session.completed",
        {
            "id": f"cs_{next(_ids)}",
            "object": "checkout.session",
            "mode": "payment" if founder else "subscription",
            "customer": customer,
            "subscription": None if founder else subscription,
            "client_reference_id": str(user_id),
            "metadata": {"plan": plan},
            "payment_status": "paid",
            "status": "complete",
        },
        created,
    )


def subscription(
    kind: str,
    sub_id: str,
    customer: str,
    status: str,
    price: str,
    created: datetime,
    period_end: datetime,
    cancel_at: datetime | None = None,
    event_id: str | None = None,
    period_end_on_item: bool = False,
) -> dict[str, Any]:
    end = int(period_end.timestamp())
    item: dict[str, Any] = {"id": "si_1", "price": {"id": price}}
    obj: dict[str, Any] = {
        "id": sub_id,
        "object": "subscription",
        "customer": customer,
        "status": status,
        "cancel_at": int(cancel_at.timestamp()) if cancel_at else None,
        "cancel_at_period_end": cancel_at is not None,
        "items": {"object": "list", "data": [item]},
    }
    # API 2025-03-31 moved current_period_end from the subscription to its items.
    if period_end_on_item:
        item["current_period_end"] = end
    else:
        obj["current_period_end"] = end
    return event(kind, obj, created, event_id)


def invoice(kind: str, customer: str, sub_id: str, created: datetime) -> dict[str, Any]:
    return event(
        kind,
        {
            "id": f"in_{next(_ids)}",
            "object": "invoice",
            "customer": customer,
            "subscription": sub_id,
            "attempt_count": 1,
            "amount_due": 500,
            "currency": "eur",
        },
        created,
    )
