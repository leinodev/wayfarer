"""The built-in asset types: label, group, whether it is owed, and the fields it carries.

Unlike categories these are fixed, so every type comes with sensible fields out of the box.
Account fields hold the last four digits at most: a full account number is never stored.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from app.core.errors import ValidationAppError
from modules.finances.models import AssetType, FieldType
from modules.finances.services.fields import MAX_KEYS, check_value

LAST4 = re.compile(r"\d{4}")


@dataclass(frozen=True)
class DetailField:
    key: str
    label: str
    type: FieldType = FieldType.TEXT
    options: Sequence[str] | None = None
    #: The whole value must match (text fields only).
    pattern: re.Pattern[str] | None = None
    hint: str | None = None


@dataclass(frozen=True)
class AssetTypeDef:
    type: AssetType
    label: str
    group: str
    fields: tuple[DetailField, ...] = ()
    liability: bool = False


def _text(key: str, label: str) -> DetailField:
    return DetailField(key, label)


def _number(key: str, label: str) -> DetailField:
    return DetailField(key, label, FieldType.NUMBER)


def _date(key: str, label: str) -> DetailField:
    return DetailField(key, label, FieldType.DATE)


def _choice(key: str, label: str, *options: str) -> DetailField:
    return DetailField(key, label, FieldType.SELECT, options)


INSTITUTION = _text("institution", "Bank or provider")
LAST_DIGITS = DetailField(
    "last4", "Last 4 digits", pattern=LAST4, hint="Only the last four digits, never the full number"
)
RATE = _number("interest_rate", "Interest rate, %")

CASH = "Cash and banking"
INVEST = "Investments"
PROPERTY = "Property"
BUSINESS = "Business and rights"
OTHER = "Other"
OWED = "Liabilities"

_TYPES = (
    AssetTypeDef(AssetType.CURRENT_ACCOUNT, "Current account", CASH, (INSTITUTION, LAST_DIGITS)),
    AssetTypeDef(
        AssetType.SAVINGS_ACCOUNT, "Savings account", CASH, (INSTITUTION, LAST_DIGITS, RATE)
    ),
    AssetTypeDef(
        AssetType.TERM_DEPOSIT,
        "Term deposit",
        CASH,
        (INSTITUTION, RATE, _date("maturity_date", "Matures on")),
    ),
    AssetTypeDef(AssetType.CASH, "Cash", CASH, (_text("location", "Kept where"),)),
    AssetTypeDef(AssetType.E_WALLET, "E-wallet", CASH, (_text("provider", "Provider"),)),
    AssetTypeDef(
        AssetType.LISTED_SHARES,
        "Listed shares",
        INVEST,
        (_text("ticker", "Ticker"), _number("quantity", "Quantity"), _text("exchange", "Exchange")),
    ),
    AssetTypeDef(
        AssetType.PRIVATE_SHARES,
        "Private company shares",
        INVEST,
        (
            _text("company", "Company"),
            _number("ownership_pct", "Ownership, %"),
            _number("shares", "Number of shares"),
        ),
    ),
    AssetTypeDef(
        AssetType.FUND,
        "Fund / ETF",
        INVEST,
        (_text("ticker", "Ticker or name"), _number("quantity", "Units"), INSTITUTION),
    ),
    AssetTypeDef(
        AssetType.BOND,
        "Bond",
        INVEST,
        (
            _text("issuer", "Issuer"),
            _number("coupon_pct", "Coupon, %"),
            _date("maturity_date", "Matures on"),
        ),
    ),
    AssetTypeDef(AssetType.BROKERAGE_ACCOUNT, "Brokerage account", INVEST, (INSTITUTION,)),
    AssetTypeDef(AssetType.PENSION, "Pension / retirement", INVEST, (INSTITUTION,)),
    AssetTypeDef(
        AssetType.CRYPTO,
        "Crypto",
        INVEST,
        (
            _text("coin", "Coin"),
            _number("quantity", "Quantity"),
            _text("wallet", "Wallet or exchange"),
        ),
    ),
    AssetTypeDef(
        AssetType.PRECIOUS_METAL,
        "Precious metals",
        INVEST,
        (
            _choice("metal", "Metal", "Gold", "Silver", "Platinum", "Palladium"),
            _number("weight_g", "Weight, g"),
            _choice("form", "Form", "Bars", "Coins", "Other"),
        ),
    ),
    AssetTypeDef(
        AssetType.REAL_ESTATE,
        "Real estate",
        PROPERTY,
        (
            _choice("kind", "Kind", "Flat", "House", "Land", "Commercial", "Other"),
            _text("location", "Location"),
            _number("area", "Area, m²"),
        ),
    ),
    AssetTypeDef(
        AssetType.VEHICLE,
        "Vehicle",
        PROPERTY,
        (_text("model", "Make and model"), _number("year", "Year")),
    ),
    AssetTypeDef(
        AssetType.VALUABLES,
        "Valuables",
        PROPERTY,
        (_choice("kind", "Kind", "Jewellery", "Art", "Watch", "Collectible", "Other"),),
    ),
    AssetTypeDef(AssetType.EQUIPMENT, "Equipment", PROPERTY),
    AssetTypeDef(
        AssetType.BUSINESS,
        "Own business",
        BUSINESS,
        (_text("legal_form", "Legal form"), _number("ownership_pct", "Ownership, %")),
    ),
    AssetTypeDef(
        AssetType.INTELLECTUAL_PROPERTY,
        "Intellectual property",
        BUSINESS,
        (_choice("kind", "Kind", "Book", "Music", "Patent", "Software", "Other"),),
    ),
    AssetTypeDef(
        AssetType.LOAN_GIVEN,
        "Money lent",
        BUSINESS,
        (_text("borrower", "Borrower"), RATE, _date("due_date", "Due back on")),
    ),
    AssetTypeDef(
        AssetType.INSURANCE_POLICY,
        "Insurance with cash value",
        OTHER,
        (_text("insurer", "Insurer"), _date("maturity_date", "Matures on")),
    ),
    AssetTypeDef(AssetType.OTHER, "Other", OTHER),
    AssetTypeDef(
        AssetType.MORTGAGE,
        "Mortgage",
        OWED,
        (_text("lender", "Lender"), RATE, _date("end_date", "Paid off on")),
        liability=True,
    ),
    AssetTypeDef(
        AssetType.LOAN,
        "Loan",
        OWED,
        (_text("lender", "Lender"), RATE, _date("end_date", "Paid off on")),
        liability=True,
    ),
    AssetTypeDef(
        AssetType.CREDIT_CARD,
        "Credit card",
        OWED,
        (_text("issuer", "Issuer"), LAST_DIGITS, _number("credit_limit", "Credit limit")),
        liability=True,
    ),
    AssetTypeDef(
        AssetType.DEBT_OWED,
        "Money owed",
        OWED,
        (_text("lender", "Owed to"), _date("due_date", "Due on")),
        liability=True,
    ),
)

ASSET_TYPES: dict[AssetType, AssetTypeDef] = {t.type: t for t in _TYPES}
LIABILITIES = frozenset(t.type for t in _TYPES if t.liability)


def is_liability(asset_type: AssetType) -> bool:
    return asset_type in LIABILITIES


def _bad(key: str, msg: str) -> ValidationAppError:
    detail = {"loc": ["body", "details", key], "msg": msg, "type": "value_error"}
    return ValidationAppError("Invalid asset", details=[detail])


def validate_details(asset_type: AssetType, values: dict[str, Any]) -> dict[str, Any]:
    """Keep only the type's own fields, each type-checked. Empty values count as absent."""
    if len(values) > MAX_KEYS:
        raise _bad("", f"At most {MAX_KEYS} values")
    out: dict[str, Any] = {}
    for field in ASSET_TYPES[asset_type].fields:
        value = values.get(field.key)
        if value is None or value == "":
            continue
        message = check_value(field, value)
        if message is None and field.pattern is not None and not field.pattern.fullmatch(value):
            message = field.hint or "Wrong format"
        if message is not None:
            raise _bad(field.key, message)
        out[field.key] = value
    return out
