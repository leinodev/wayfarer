"""Exchange rates: a Frankfurter client, a DB cache, and conversion with business-day fallback."""

import json
import logging
from datetime import date, timedelta
from decimal import Decimal

import httpx
import pytest
from sqlalchemy.orm import Session

from modules.finances.models import FinFxRate
from modules.finances.services.fx import (
    CURRENCIES,
    FrankfurterProvider,
    FxConverter,
    FxUnavailableError,
)

D = date
TODAY = D(2026, 11, 20)


class CountingProvider:
    """Weekday rates for every requested quote; counts calls."""

    def __init__(self, rates: dict[str, Decimal], fail: bool = False) -> None:
        self.rates, self.fail, self.calls = rates, fail, 0

    def series(self, start: date, end: date, quotes: set[str]) -> dict[date, dict[str, Decimal]]:
        self.calls += 1
        if self.fail:
            raise FxUnavailableError("down")
        out: dict[date, dict[str, Decimal]] = {}
        day = start
        while day <= end:
            if day.weekday() < 5:
                out[day] = {q: self.rates[q] for q in quotes}
            day += timedelta(days=1)
        return out


def seed(db: Session, day: date, **rates: str) -> None:
    for quote, rate in rates.items():
        db.add(FinFxRate(day=day, quote=quote, rate=Decimal(rate)))
    db.flush()


def test_currencies_are_iso_codes_including_eur() -> None:
    assert {"EUR", "USD", "GBP", "CHF", "JPY"} <= CURRENCIES
    # Not published by the ECB; Frankfurter v2 blends other central banks.
    assert {"AED", "GEL", "RUB"} <= CURRENCIES
    assert all(len(c) == 3 and c.isupper() for c in CURRENCIES)


def test_provider_requests_a_v2_time_series_and_parses_it() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        # The v2 shape: one row per date and quote, EUR base (as returned live on 2026-12-10).
        body = [
            {"date": "2026-11-05", "base": "EUR", "quote": "GEL", "rate": 2.8227},
            {"date": "2026-11-05", "base": "EUR", "quote": "USD", "rate": 1.1},
            {"date": "2026-11-06", "base": "EUR", "quote": "USD", "rate": 1.12},
        ]
        return httpx.Response(200, content=json.dumps(body))

    provider = FrankfurterProvider(
        "https://fx.example/v2", timeout=5, transport=httpx.MockTransport(handler)
    )
    got = provider.series(D(2026, 11, 2), D(2026, 11, 6), {"USD", "GEL"})
    assert got == {
        D(2026, 11, 5): {"USD": Decimal("1.1"), "GEL": Decimal("2.8227")},
        D(2026, 11, 6): {"USD": Decimal("1.12")},
    }
    [request] = seen
    assert request.url.path == "/v2/rates"
    assert dict(request.url.params) == {
        "from": "2026-11-02",
        "to": "2026-11-06",
        "base": "EUR",
        "quotes": "GEL,USD",
    }


def test_provider_ignores_rows_for_other_bases() -> None:
    body = [{"date": "2026-11-05", "base": "USD", "quote": "GEL", "rate": 2.6}]
    provider = FrankfurterProvider(
        "https://fx.example/v2",
        timeout=5,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=json.dumps(body))),
    )
    assert provider.series(D(2026, 11, 2), D(2026, 11, 6), {"GEL"}) == {}


@pytest.mark.parametrize("response", [httpx.Response(503), httpx.Response(200, content=b"<html>")])
def test_provider_failures_raise_fx_unavailable(response: httpx.Response) -> None:
    provider = FrankfurterProvider(
        "https://fx.example/v1", timeout=5, transport=httpx.MockTransport(lambda _: response)
    )
    with pytest.raises(FxUnavailableError):
        provider.series(D(2026, 11, 2), D(2026, 11, 6), {"USD"})


def test_same_currency_needs_no_rate(db: Session) -> None:
    fx = FxConverter(db, provider=None)
    assert fx.convert(Decimal("12.34"), "USD", "USD", D(2026, 1, 1)) == Decimal("12.34")


def test_weekend_uses_the_last_business_day(db: Session) -> None:
    seed(db, D(2026, 11, 6), USD="1.10")  # Friday
    fx = FxConverter(db, provider=None)
    assert fx.convert(Decimal("110"), "USD", "EUR", D(2026, 11, 8)) == Decimal("100.00")
    assert fx.convert(Decimal("100"), "EUR", "USD", D(2026, 11, 7)) == Decimal("110.00")


def test_cross_rates_go_through_eur(db: Session) -> None:
    seed(db, D(2026, 11, 6), USD="1.25", GBP="0.80")
    fx = FxConverter(db, provider=None)
    assert fx.convert(Decimal("100"), "USD", "GBP", D(2026, 11, 6)) == Decimal("64.00")


def test_no_rate_means_none(db: Session) -> None:
    seed(db, D(2026, 11, 6), USD="1.10")
    fx = FxConverter(db, provider=None)
    assert fx.convert(Decimal("1"), "USD", "EUR", D(2026, 11, 5)) is None  # only later rates
    assert fx.convert(Decimal("1"), "JPY", "EUR", D(2026, 11, 9)) is None


def test_prepare_fetches_once_and_caches(db: Session) -> None:
    provider = CountingProvider({"USD": Decimal("1.10")})
    fx = FxConverter(db, provider, today=TODAY)
    fx.prepare(D(2026, 11, 2), D(2026, 11, 13), {"USD", "EUR"})
    assert provider.calls == 1
    assert fx.convert(Decimal("110"), "USD", "EUR", D(2026, 11, 8)) == Decimal("100.00")
    FxConverter(db, provider, today=TODAY).prepare(D(2026, 11, 2), D(2026, 11, 13), {"USD"})
    assert provider.calls == 1


def test_prepare_skips_eur_only(db: Session) -> None:
    provider = CountingProvider({})
    FxConverter(db, provider, today=TODAY).prepare(D(2026, 11, 2), D(2026, 11, 13), {"EUR"})
    assert provider.calls == 0


def test_future_dates_use_the_latest_rate(db: Session) -> None:
    provider = CountingProvider({"USD": Decimal("1.10")})
    fx = FxConverter(db, provider, today=TODAY)
    fx.prepare(D(2026, 11, 16), D(2027, 3, 1), {"USD"})
    assert fx.convert(Decimal("110"), "USD", "EUR", D(2027, 2, 1)) == Decimal("100.00")


def test_provider_failure_falls_back_to_the_cache(
    db: Session, caplog: pytest.LogCaptureFixture
) -> None:
    seed(db, D(2026, 10, 30), USD="1.10")
    fx = FxConverter(db, CountingProvider({}, fail=True), today=TODAY)
    with caplog.at_level(logging.WARNING):
        fx.prepare(D(2026, 11, 2), D(2026, 11, 13), {"USD"})
    assert any(r.getMessage() == "fin_fx_fetch_failed" for r in caplog.records)
    assert fx.convert(Decimal("110"), "USD", "EUR", D(2026, 11, 10)) == Decimal("100.00")


def test_without_a_provider_nothing_is_fetched(db: Session) -> None:
    fx = FxConverter(db, provider=None, today=TODAY)
    fx.prepare(D(2026, 11, 2), D(2026, 11, 13), {"USD"})
    assert fx.convert(Decimal("1"), "USD", "EUR", D(2026, 11, 10)) is None
