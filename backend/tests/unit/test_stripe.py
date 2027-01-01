import json
import time

import httpx
import pytest

from app.billing.stripe import (
    HttpStripeClient,
    SignatureError,
    StripeError,
    encode_form,
    sign_payload,
    verify_signature,
)

SECRET = "whsec_unit"  # noqa: S105
PAYLOAD = json.dumps({"id": "evt_1", "type": "invoice.paid", "data": {"object": {}}}).encode()


class TestSignature:
    def test_valid_signature_returns_the_event(self) -> None:
        now = int(time.time())
        header = sign_payload(PAYLOAD, SECRET, now)
        assert verify_signature(PAYLOAD, header, SECRET, now=now)["id"] == "evt_1"

    def test_wrong_secret(self) -> None:
        now = int(time.time())
        with pytest.raises(SignatureError):
            verify_signature(PAYLOAD, sign_payload(PAYLOAD, "whsec_other", now), SECRET, now=now)

    def test_tampered_body(self) -> None:
        now = int(time.time())
        header = sign_payload(PAYLOAD, SECRET, now)
        with pytest.raises(SignatureError):
            verify_signature(PAYLOAD.replace(b"evt_1", b"evt_2"), header, SECRET, now=now)

    def test_old_timestamp_is_a_replay(self) -> None:
        now = int(time.time())
        header = sign_payload(PAYLOAD, SECRET, now - 301)
        with pytest.raises(SignatureError):
            verify_signature(PAYLOAD, header, SECRET, now=now)

    def test_any_v1_may_match_during_secret_rotation(self) -> None:
        now = int(time.time())
        good = sign_payload(PAYLOAD, SECRET, now).split("v1=")[1]
        header = f"t={now},v1={'0' * 64},v1={good},v0=ignored"
        assert verify_signature(PAYLOAD, header, SECRET, now=now)["type"] == "invoice.paid"

    @pytest.mark.parametrize("header", ["", "garbage", "t=abc,v1=00", "v1=00", "t=1"])
    def test_malformed_header(self, header: str) -> None:
        with pytest.raises(SignatureError):
            verify_signature(PAYLOAD, header, SECRET, now=int(time.time()))

    def test_signed_but_not_json(self) -> None:
        now = int(time.time())
        with pytest.raises(SignatureError):
            verify_signature(b"not json", sign_payload(b"not json", SECRET, now), SECRET, now=now)

    def test_empty_secret_never_verifies(self) -> None:
        now = int(time.time())
        with pytest.raises(SignatureError):
            verify_signature(PAYLOAD, sign_payload(PAYLOAD, "", now), "", now=now)


def test_form_encoding_nests_like_stripe() -> None:
    assert encode_form(
        {
            "mode": "subscription",
            "line_items": [{"price": "price_1", "quantity": 1}],
            "automatic_tax": {"enabled": True},
            "metadata": {"plan": "plus_monthly"},
            "skip": None,
        }
    ) == [
        ("mode", "subscription"),
        ("line_items[0][price]", "price_1"),
        ("line_items[0][quantity]", "1"),
        ("automatic_tax[enabled]", "true"),
        ("metadata[plan]", "plus_monthly"),
    ]


class TestHttpClient:
    def client(self, handler: httpx.MockTransport) -> HttpStripeClient:
        return HttpStripeClient("sk_test_1", "https://stripe.test", transport=handler)

    def test_create_customer(self) -> None:
        seen: list[httpx.Request] = []

        def handle(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(200, json={"id": "cus_1"})

        assert (
            self.client(httpx.MockTransport(handle)).create_customer("a@example.com", "u-1")
            == "cus_1"
        )
        (request,) = seen
        assert request.method == "POST"
        assert str(request.url) == "https://stripe.test/v1/customers"
        assert request.headers["Authorization"] == "Bearer sk_test_1"
        assert request.headers["Idempotency-Key"]
        form = dict(httpx.QueryParams(request.content.decode()))
        assert form == {"email": "a@example.com", "metadata[user_id]": "u-1"}

    def test_checkout_returns_the_session(self) -> None:
        def handle(request: httpx.Request) -> httpx.Response:
            assert request.url.path == "/v1/checkout/sessions"
            assert request.headers["Idempotency-Key"] == "key-1"
            return httpx.Response(200, json={"id": "cs_1", "url": "https://pay.test/cs_1"})

        session = self.client(httpx.MockTransport(handle)).create_checkout(
            {"mode": "payment"}, "key-1"
        )
        assert session["url"] == "https://pay.test/cs_1"

    def test_portal_cancel_and_delete(self) -> None:
        calls: list[tuple[str, str, str]] = []

        def handle(request: httpx.Request) -> httpx.Response:
            calls.append((request.method, request.url.path, request.content.decode()))
            if request.url.path == "/v1/billing_portal/sessions":
                return httpx.Response(200, json={"url": "https://portal.test/s"})
            return httpx.Response(200, json={"id": "x", "deleted": True})

        client = self.client(httpx.MockTransport(handle))
        assert client.create_portal("cus_1", "https://app.test/settings") == "https://portal.test/s"
        client.set_cancel_at_period_end("sub_1", True)
        client.cancel_subscription("sub_2")
        client.delete_customer("cus_1")
        assert calls[1:] == [
            ("POST", "/v1/subscriptions/sub_1", "cancel_at_period_end=true"),
            ("DELETE", "/v1/subscriptions/sub_2", ""),
            ("DELETE", "/v1/customers/cus_1", ""),
        ]

    def test_errors_carry_stripe_code_not_the_message(self) -> None:
        def handle(_: httpx.Request) -> httpx.Response:
            return httpx.Response(
                400, json={"error": {"type": "invalid_request_error", "code": "resource_missing"}}
            )

        with pytest.raises(StripeError) as info:
            self.client(httpx.MockTransport(handle)).delete_customer("cus_gone")
        assert info.value.status == 400
        assert info.value.code == "resource_missing"

    def test_network_failure_is_a_stripe_error(self) -> None:
        def handle(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("down", request=request)

        with pytest.raises(StripeError):
            self.client(httpx.MockTransport(handle)).create_customer("a@example.com", "u-1")
