"""The few Stripe calls Wayfarer makes, and webhook signature checks.

No SDK: four endpoints and an HMAC. `HttpStripeClient` talks to `STRIPE_API_BASE` (E2E points
it at a local fake); `FakeStripeClient` keeps everything in memory for tests. Errors carry
Stripe's code and HTTP status, never the message (it can echo customer details).
"""

import hashlib
import hmac
import itertools
import json
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings

SIGNATURE_TOLERANCE_SECONDS = 300
TIMEOUT_SECONDS = 10.0


class SignatureError(Exception):
    pass


class StripeError(Exception):
    def __init__(self, status: int | None, code: str | None):
        super().__init__(f"Stripe error {status} {code}")
        self.status = status
        self.code = code


def sign_payload(payload: bytes, secret: str, timestamp: int) -> str:
    """A `Stripe-Signature` header value (tests and the E2E fake sign events this way)."""
    mac = hmac.new(secret.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256)
    return f"t={timestamp},v1={mac.hexdigest()}"


def verify_signature(
    payload: bytes,
    header: str,
    secret: str,
    now: int | None = None,
    tolerance: int = SIGNATURE_TOLERANCE_SECONDS,
) -> dict[str, Any]:
    """Check the header and return the parsed event. Raises SignatureError."""
    if not secret:
        raise SignatureError("no webhook secret configured")
    timestamp: int | None = None
    signatures: list[str] = []
    for part in header.split(","):
        key, _, value = part.strip().partition("=")
        if key == "t" and value.isdigit():
            timestamp = int(value)
        elif key == "v1" and value:
            signatures.append(value)
    if timestamp is None or not signatures:
        raise SignatureError("malformed signature header")
    if abs((now if now is not None else int(time.time())) - timestamp) > tolerance:
        raise SignatureError("timestamp outside the tolerance")
    expected = sign_payload(payload, secret, timestamp).split("v1=")[1]
    if not any(hmac.compare_digest(expected, s) for s in signatures):
        raise SignatureError("no matching signature")
    try:
        event = json.loads(payload)
    except ValueError as exc:
        raise SignatureError("payload is not JSON") from exc
    if not isinstance(event, dict):
        raise SignatureError("payload is not an event")
    return event


def _flatten(prefix: str, value: Any) -> list[tuple[str, str]]:
    if value is None:
        return []
    if isinstance(value, Mapping):
        return [p for k, v in value.items() for p in _flatten(f"{prefix}[{k}]" if prefix else k, v)]
    if isinstance(value, list | tuple):
        return [p for i, v in enumerate(value) for p in _flatten(f"{prefix}[{i}]", v)]
    if isinstance(value, bool):
        return [(prefix, "true" if value else "false")]
    return [(prefix, str(value))]


def encode_form(params: Mapping[str, Any]) -> list[tuple[str, str]]:
    """Stripe's form encoding: nested keys as `a[b][0][c]`; None values are left out."""
    return _flatten("", params)


class StripeClient(Protocol):
    def create_customer(self, email: str, user_id: str) -> str: ...

    def create_checkout(self, params: dict[str, Any], idempotency_key: str) -> dict[str, Any]: ...

    def create_portal(self, customer: str, return_url: str) -> str: ...

    def set_cancel_at_period_end(self, subscription: str, value: bool) -> None: ...

    def cancel_subscription(self, subscription: str) -> None: ...

    def delete_customer(self, customer: str) -> None: ...


class HttpStripeClient:
    def __init__(
        self, secret_key: str, api_base: str, transport: httpx.BaseTransport | None = None
    ):
        self._client = httpx.Client(
            base_url=api_base.rstrip("/"),
            headers={"Authorization": f"Bearer {secret_key}"},
            timeout=TIMEOUT_SECONDS,
            transport=transport,
        )

    def _call(
        self,
        method: str,
        path: str,
        params: Mapping[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        content = urlencode(encode_form(params)) if params else None
        if content is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        try:
            response = self._client.request(method, path, content=content, headers=headers)
        except httpx.HTTPError as exc:
            raise StripeError(None, "network_error") from exc
        try:
            body = response.json()
        except ValueError:
            body = {}
        if response.status_code >= 400:
            error = body.get("error", {}) if isinstance(body, dict) else {}
            raise StripeError(response.status_code, error.get("code") or error.get("type"))
        return body if isinstance(body, dict) else {}

    def create_customer(self, email: str, user_id: str) -> str:
        body = self._call(
            "POST",
            "/v1/customers",
            {"email": email, "metadata": {"user_id": user_id}},
            idempotency_key=str(uuid.uuid4()),
        )
        return str(body["id"])

    def create_checkout(self, params: dict[str, Any], idempotency_key: str) -> dict[str, Any]:
        return self._call("POST", "/v1/checkout/sessions", params, idempotency_key)

    def create_portal(self, customer: str, return_url: str) -> str:
        body = self._call(
            "POST", "/v1/billing_portal/sessions", {"customer": customer, "return_url": return_url}
        )
        return str(body["url"])

    def set_cancel_at_period_end(self, subscription: str, value: bool) -> None:
        self._call("POST", f"/v1/subscriptions/{subscription}", {"cancel_at_period_end": value})

    def cancel_subscription(self, subscription: str) -> None:
        self._call("DELETE", f"/v1/subscriptions/{subscription}")

    def delete_customer(self, customer: str) -> None:
        self._call("DELETE", f"/v1/customers/{customer}")


@dataclass
class FakeStripeClient:
    customers: dict[str, tuple[str, str]] = field(default_factory=dict)
    checkouts: list[dict[str, Any]] = field(default_factory=list)
    portals: list[tuple[str, str]] = field(default_factory=list)
    cancel_at_period_end: list[tuple[str, bool]] = field(default_factory=list)
    cancelled: list[str] = field(default_factory=list)
    deleted_customers: list[str] = field(default_factory=list)
    _ids: "itertools.count[int]" = field(default_factory=lambda: itertools.count(1))

    def create_customer(self, email: str, user_id: str) -> str:
        customer = f"cus_test_{next(self._ids)}"
        self.customers[customer] = (email, user_id)
        return customer

    def create_checkout(self, params: dict[str, Any], idempotency_key: str) -> dict[str, Any]:
        self.checkouts.append(params)
        session = f"cs_test_{len(self.checkouts)}"
        return {"id": session, "url": f"https://checkout.stripe.test/{session}"}

    def create_portal(self, customer: str, return_url: str) -> str:
        self.portals.append((customer, return_url))
        return "https://billing.stripe.test/session"

    def set_cancel_at_period_end(self, subscription: str, value: bool) -> None:
        self.cancel_at_period_end.append((subscription, value))

    def cancel_subscription(self, subscription: str) -> None:
        self.cancelled.append(subscription)

    def delete_customer(self, customer: str) -> None:
        self.deleted_customers.append(customer)


_override: StripeClient | None = None
_fake = FakeStripeClient()


def set_stripe(client: StripeClient | None) -> None:
    global _override
    _override = client


def get_stripe() -> StripeClient:
    if _override is not None:
        return _override
    settings = get_settings()
    if settings.stripe_backend == "fake":
        return _fake
    return HttpStripeClient(settings.stripe_secret_key, settings.stripe_api_base)
