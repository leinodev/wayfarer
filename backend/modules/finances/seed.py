"""Demo finances for the seeded user. Replaces whatever finance data that user already has."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Goal, User
from modules.finances.models import (
    AssetType,
    CategoryScope,
    FieldType,
    FinAsset,
    FinAssetValuation,
    FinCategory,
    FinCategoryField,
    FinItem,
    FinItemCategory,
    FinLink,
    FinSettings,
    Frequency,
    ItemKind,
)
from modules.finances.services.recurrence import add_months


def _clear(db: Session, user: User) -> None:
    # Links, marks, item categories, fields and valuations go with their parents (CASCADE).
    for model in (FinItem, FinCategory, FinAsset, FinSettings):
        db.execute(delete(model).where(model.user_id == user.id))
    db.flush()


def seed(db: Session, user: User, today: date) -> None:
    _clear(db, user)
    db.add(FinSettings(user_id=user.id, base_currency="EUR"))

    def goal_id(title: str) -> Any:
        return db.scalar(select(Goal.id).where(Goal.user_id == user.id, Goal.title == title))

    def category(name: str, color: str, scope: CategoryScope, order: int) -> FinCategory:
        c = FinCategory(user_id=user.id, name=name, color=color, applies_to=scope, sort_order=order)
        db.add(c)
        db.flush()
        return c

    def field(c: FinCategory, key: str, label: str, kind: FieldType, **kw: Any) -> FinCategoryField:
        f = FinCategoryField(
            user_id=user.id, category_id=c.id, key=key, label=label, type=kind, **kw
        )
        db.add(f)
        db.flush()
        return f

    housing = category("Housing", "sky", CategoryScope.EXPENSE, 0)
    subscriptions = category("Subscriptions", "violet", CategoryScope.EXPENSE, 1)
    work = category("Work", "green", CategoryScope.INCOME, 2)
    landlord = field(housing, "landlord", "Landlord", FieldType.TEXT)
    contract_end = field(housing, "contract-end", "Contract end", FieldType.DATE, sort_order=1)
    provider = field(
        subscriptions, "provider", "Provider", FieldType.SELECT, options=["Vodafone", "Telekom"]
    )

    since = add_months(today.replace(day=1), -6)

    def item(title: str, kind: ItemKind, amount: str, *cats: FinCategory, **kw: Any) -> FinItem:
        i = FinItem(
            user_id=user.id,
            kind=kind,
            title=title,
            amount=Decimal(amount),
            currency=kw.pop("currency", "EUR"),
            frequency=kw.pop("frequency", Frequency.MONTHLY),
            start_date=kw.pop("start_date", since),
            **kw,
        )
        db.add(i)
        db.flush()
        db.add_all(FinItemCategory(user_id=user.id, item_id=i.id, category_id=c.id) for c in cats)
        return i

    salary = item("Salary", ItemKind.INCOME, "2400", work)
    freelance = item(
        "Freelance", ItemKind.INCOME, "600", work, currency="USD",
        frequency=Frequency.ONCE, start_date=today - timedelta(days=20),
    )  # fmt: skip
    rent = item(
        "Rent", ItemKind.EXPENSE, "900", housing, reminder_days=[10, 5, 3],
        field_values={
            str(landlord.id): "Mrs. Weber",
            str(contract_end.id): add_months(today, 18).isoformat(),
        },
    )  # fmt: skip
    gym = item(
        "Gym", ItemKind.EXPENSE, "40", subscriptions,
        start_date=since + timedelta(days=4), reminder_days=[3], goal_id=goal_id("Workout"),
    )  # fmt: skip
    item(
        "Phone", ItemKind.EXPENSE, "25", subscriptions, currency="USD",
        start_date=since + timedelta(days=11), field_values={str(provider.id): "Telekom"},
    )  # fmt: skip
    course = item(
        "Course fee", ItemKind.EXPENSE, "300", frequency=Frequency.ONCE,
        start_date=today + timedelta(days=14), reminder_days=[10, 3],
        goal_id=goal_id("Finish the ML course"),
    )  # fmt: skip
    db.add_all(
        [
            FinLink(user_id=user.id, income_id=salary.id, expense_id=rent.id),
            FinLink(user_id=user.id, income_id=salary.id, expense_id=gym.id, amount=Decimal(40)),
            FinLink(user_id=user.id, income_id=freelance.id, expense_id=course.id),
        ]
    )
    db.flush()

    def asset(name: str, kind: AssetType, *values: tuple[int, str], **kw: Any) -> FinAsset:
        a = FinAsset(user_id=user.id, type=kind, name=name, currency="EUR", **kw)
        db.add(a)
        db.flush()
        db.add_all(
            FinAssetValuation(
                user_id=user.id, asset_id=a.id, valued_on=add_months(today, -months),
                value=Decimal(value),
            )
            for months, value in values
        )  # fmt: skip
        return a

    # A bank account has no worth of its own: it is listed, but never valued.
    asset(
        "Main account", AssetType.CURRENT_ACCOUNT,
        details={"institution": "Demo Bank", "last4": "4821"},
    )  # fmt: skip
    asset("ETF savings", AssetType.FUND, (6, "7200"), (3, "7900"), (0, "8400"))
    asset(
        "Student loan", AssetType.LOAN, (0, "4200"),
        details={"lender": "Demo Bank", "interest_rate": 3.5},
    )  # fmt: skip
    db.flush()
