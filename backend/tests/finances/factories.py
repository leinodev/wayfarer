"""Finance test data builders. Every helper flushes so ids and server defaults are populated."""

import itertools
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.models import User
from modules.finances.models import (
    AssetType,
    CategoryScope,
    FieldType,
    FinAsset,
    FinAssetValuation,
    FinCategory,
    FinCategoryField,
    FinItem,
    FinLink,
    Frequency,
    ItemKind,
)

_seq = itertools.count(1)


def make_item(db: Session, user: User, **kw: Any) -> FinItem:
    item = FinItem(
        user_id=user.id,
        kind=kw.pop("kind", ItemKind.EXPENSE),
        title=kw.pop("title", f"Item {next(_seq)}"),
        amount=kw.pop("amount", Decimal("100.00")),
        currency=kw.pop("currency", "EUR"),
        frequency=kw.pop("frequency", Frequency.MONTHLY),
        start_date=kw.pop("start_date", date(2026, 1, 1)),
        **kw,
    )
    db.add(item)
    db.flush()
    return item


def make_income(db: Session, user: User, **kw: Any) -> FinItem:
    return make_item(db, user, kind=ItemKind.INCOME, **kw)


def make_category(db: Session, user: User, **kw: Any) -> FinCategory:
    category = FinCategory(
        user_id=user.id,
        name=kw.pop("name", f"Category {next(_seq)}"),
        color=kw.pop("color", "sky"),
        applies_to=kw.pop("applies_to", CategoryScope.BOTH),
        **kw,
    )
    db.add(category)
    db.flush()
    return category


def make_field(db: Session, category: FinCategory, **kw: Any) -> FinCategoryField:
    n = next(_seq)
    field = FinCategoryField(
        user_id=category.user_id,
        category_id=category.id,
        key=kw.pop("key", f"field-{n}"),
        label=kw.pop("label", f"Field {n}"),
        type=kw.pop("type", FieldType.TEXT),
        **kw,
    )
    db.add(field)
    db.flush()
    return field


def make_link(db: Session, income: FinItem, expense: FinItem, **kw: Any) -> FinLink:
    link = FinLink(user_id=income.user_id, income_id=income.id, expense_id=expense.id, **kw)
    db.add(link)
    db.flush()
    return link


def make_asset(db: Session, user: User, **kw: Any) -> FinAsset:
    asset = FinAsset(
        user_id=user.id,
        type=AssetType(kw.pop("type", AssetType.CURRENT_ACCOUNT)),
        name=kw.pop("name", f"Asset {next(_seq)}"),
        currency=kw.pop("currency", "EUR"),
        **kw,
    )
    db.add(asset)
    db.flush()
    return asset


def make_valuation(db: Session, asset: FinAsset, on: date, value: str) -> FinAssetValuation:
    valuation = FinAssetValuation(
        user_id=asset.user_id, asset_id=asset.id, valued_on=on, value=Decimal(value)
    )
    db.add(valuation)
    db.flush()
    return valuation
