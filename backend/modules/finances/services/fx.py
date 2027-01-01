"""Currency conversion at ECB reference rates (via Frankfurter), cached in fin_fx_rates.

Only dates and currency codes ever leave the server. Rates for past days never change, so the
cache is permanent; a failed fetch falls back to whatever is cached.
"""

import json
import logging
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from modules.finances.models import FinFxRate

logger = logging.getLogger(__name__)

BASE = "EUR"
#: Currencies items can use: the ECB reference set plus EUR, and AED, GEL and RUB, which the ECB
#: does not publish (Frankfurter v2 blends rates from other central banks for those).
CURRENCIES = frozenset(
    {
        "AED", "AUD", "BRL", "CAD", "CHF", "CNY", "CZK", "DKK", "EUR", "GBP",
        "GEL", "HKD", "HUF", "IDR", "ILS", "INR", "ISK", "JPY", "KRW", "MXN",
        "MYR", "NOK", "NZD", "PHP", "PLN", "RON", "RUB", "SEK", "SGD", "THB",
        "TRY", "USD", "ZAR",
    }
)  # fmt: skip
CENT = Decimal("0.01")
#: Central banks publish on business days only; a lookup may need the rate from a few days earlier.
LOOKBACK_DAYS = 7
RECENT_DAYS = 4


class FxUnavailableError(Exception):
    """The rate provider could not be reached or answered with something unusable."""


class FxProvider(Protocol):
    def series(self, start: date, end: date, quotes: set[str]) -> dict[date, dict[str, Decimal]]:
        """EUR -> quote rates per business day in [start, end]."""
        ...


class FrankfurterProvider:
    def __init__(
        self, url: str, timeout: float, transport: httpx.BaseTransport | None = None
    ) -> None:
        self.url, self.timeout, self.transport = url.rstrip("/"), timeout, transport

    def series(self, start: date, end: date, quotes: set[str]) -> dict[date, dict[str, Decimal]]:
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as client:
                response = client.get(
                    f"{self.url}/rates",
                    params={
                        "from": start.isoformat(),
                        "to": end.isoformat(),
                        "base": BASE,
                        "quotes": ",".join(sorted(quotes)),
                    },
                )
                response.raise_for_status()
            # v2: one row per date and quote, e.g. {"date", "base": "EUR", "quote": "GEL", "rate"}.
            rows = json.loads(response.text, parse_float=Decimal, parse_int=Decimal)
            out: dict[date, dict[str, Decimal]] = {}
            for row in rows:
                if row["base"] != BASE or row["quote"] not in quotes:
                    continue
                day = date.fromisoformat(row["date"])
                out.setdefault(day, {})[row["quote"]] = Decimal(row["rate"])
            return out
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise FxUnavailableError(type(exc).__name__) from exc


class FxConverter:
    """Converts amounts between currencies on a date, using the latest rate on or before it."""

    def __init__(self, db: Session, provider: FxProvider | None, today: date | None = None) -> None:
        self.db, self.provider = db, provider
        self.today = today or datetime.now(UTC).date()
        self._memo: dict[tuple[str, date], Decimal | None] = {}

    def prepare(self, lo: date, hi: date, currencies: set[str]) -> None:
        """Make sure rates for [lo, hi] are cached: at most one provider call per request."""
        quotes = {c for c in currencies if c != BASE}
        if not quotes or self.provider is None:
            return
        end = min(hi, self.today)
        start = min(lo, end) - timedelta(days=LOOKBACK_DAYS)
        missing = {q for q in quotes if not self._covered(q, start, end)}
        if not missing:
            return
        try:
            series = self.provider.series(start, end, missing)
        except FxUnavailableError:
            logger.warning("fin_fx_fetch_failed", extra={"quotes": len(missing)})
            return
        rows = [
            {"day": day, "quote": quote, "rate": rate}
            for day, rates in series.items()
            for quote, rate in rates.items()
            if quote in missing
        ]
        if rows:
            self.db.execute(insert(FinFxRate).values(rows).on_conflict_do_nothing())
            self.db.flush()
        self._memo.clear()
        logger.info("fin_fx_fetched", extra={"days": len(series), "quotes": len(missing)})

    def _covered(self, quote: str, start: date, end: date) -> bool:
        def has(lo: date, hi: date) -> bool:
            query = select(FinFxRate.day).where(
                FinFxRate.quote == quote, FinFxRate.day.between(lo, hi)
            )
            return self.db.scalar(query.limit(1)) is not None

        return has(start, start + timedelta(days=LOOKBACK_DAYS)) and has(
            end - timedelta(days=RECENT_DAYS), end
        )

    def rate(self, currency: str, on: date) -> Decimal | None:
        """EUR -> currency on `on` (or the latest business day before it)."""
        if currency == BASE:
            return Decimal(1)
        key = (currency, on)
        if key not in self._memo:
            query = (
                select(FinFxRate.rate)
                .where(FinFxRate.quote == currency, FinFxRate.day <= on)
                .order_by(FinFxRate.day.desc())
                .limit(1)
            )
            self._memo[key] = self.db.scalar(query)
        return self._memo[key]

    def convert(self, amount: Decimal, source: str, target: str, on: date) -> Decimal | None:
        if source == target:
            return amount
        from_rate, to_rate = self.rate(source, on), self.rate(target, on)
        if from_rate is None or to_rate is None:
            return None
        try:
            return (amount / from_rate * to_rate).quantize(CENT, rounding=ROUND_HALF_UP)
        except (InvalidOperation, ZeroDivisionError):
            return None
