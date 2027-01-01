"""Schema guarantees for finance items, categories, links and occurrence marks."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import User
from modules.finances.models import (
    FinCategory,
    FinItem,
    FinItemCategory,
    FinLink,
    FinOccurrenceMark,
    FinSettings,
    MarkStatus,
)
from modules.finances.repositories import purge_orphans
from tests.factories import make_user
from tests.finances.factories import make_category, make_income, make_item, make_link


def assert_rejected(db: Session, obj: Any) -> None:
    with pytest.raises(IntegrityError), db.begin_nested():
        db.add(obj)
        db.flush()


def _item(user: User, **kw: Any) -> FinItem:
    defaults: dict[str, Any] = {
        "kind": "expense",
        "title": "Rent",
        "amount": Decimal("900"),
        "currency": "EUR",
        "frequency": "monthly",
        "start_date": date(2026, 1, 1),
    }
    return FinItem(user_id=user.id, **(defaults | kw))


def test_defaults(db: Session) -> None:
    item = make_item(db, make_user(db))
    db.refresh(item)
    assert item.reminder_days == []
    assert item.field_values == {}
    assert item.notes == ""
    assert item.goal_id is None
    assert item.archived_at is None


def test_amount_must_be_positive(db: Session) -> None:
    user = make_user(db)
    assert_rejected(db, _item(user, amount=Decimal("0")))
    assert_rejected(db, _item(user, amount=Decimal("-5")))


def test_end_date_not_before_start(db: Session) -> None:
    user = make_user(db)
    assert_rejected(db, _item(user, start_date=date(2026, 5, 1), end_date=date(2026, 4, 30)))
    make_item(db, user, start_date=date(2026, 5, 1), end_date=date(2026, 5, 1))


def test_at_most_five_reminder_days(db: Session) -> None:
    assert_rejected(db, _item(make_user(db), reminder_days=[1, 2, 3, 4, 5, 6]))


def test_category_names_are_unique_per_user_ignoring_case(db: Session) -> None:
    user = make_user(db)
    make_category(db, user, name="Housing")
    assert_rejected(db, FinCategory(user_id=user.id, name="housing", color="sky"))
    make_category(db, make_user(db), name="Housing")


def test_link_carries_share_or_amount_not_both(db: Session) -> None:
    user = make_user(db)
    income, expense = make_income(db, user), make_item(db, user)
    both = FinLink(
        user_id=user.id,
        income_id=income.id,
        expense_id=expense.id,
        share_pct=Decimal("50"),
        amount=Decimal("10"),
    )
    assert_rejected(db, both)


@pytest.mark.parametrize("share", [Decimal("0"), Decimal("100.01")])
def test_share_is_a_percentage(db: Session, share: Decimal) -> None:
    user = make_user(db)
    income, expense = make_income(db, user), make_item(db, user)
    link = FinLink(user_id=user.id, income_id=income.id, expense_id=expense.id, share_pct=share)
    assert_rejected(db, link)


def test_link_pairs_are_unique_and_never_self(db: Session) -> None:
    user = make_user(db)
    income, expense = make_income(db, user), make_item(db, user)
    make_link(db, income, expense, share_pct=Decimal("100"))
    assert_rejected(db, FinLink(user_id=user.id, income_id=income.id, expense_id=expense.id))
    assert_rejected(db, FinLink(user_id=user.id, income_id=income.id, expense_id=income.id))


def test_one_mark_per_occurrence(db: Session) -> None:
    item = make_item(db, make_user(db))
    db.add(FinOccurrenceMark(user_id=item.user_id, item_id=item.id, occurs_on=date(2026, 2, 1)))
    db.flush()
    duplicate = FinOccurrenceMark(
        user_id=item.user_id, item_id=item.id, occurs_on=date(2026, 2, 1), status=MarkStatus.PAID
    )
    assert_rejected(db, duplicate)


def test_deleting_an_item_removes_its_links_marks_and_categories(db: Session) -> None:
    user = make_user(db)
    income, expense = make_income(db, user), make_item(db, user)
    category = make_category(db, user)
    make_link(db, income, expense)
    db.add(FinItemCategory(user_id=user.id, item_id=expense.id, category_id=category.id))
    db.add(FinOccurrenceMark(user_id=user.id, item_id=expense.id, occurs_on=date(2026, 1, 1)))
    db.flush()
    db.execute(delete(FinItem).where(FinItem.id == expense.id))
    for model in (FinLink, FinOccurrenceMark, FinItemCategory):
        assert db.scalar(select(func.count()).select_from(model)) == 0


def test_purge_orphans_removes_only_rows_of_deleted_users(db: Session) -> None:
    gone, kept = make_user(db), make_user(db)
    for user in (gone, kept):
        make_link(db, make_income(db, user), make_item(db, user))
        make_category(db, user)
        db.add(FinSettings(user_id=user.id, base_currency="EUR"))
    db.flush()
    db.delete(gone)
    db.flush()
    assert purge_orphans(db) > 0
    for model in (FinItem, FinLink, FinCategory, FinSettings):
        owners = set(db.scalars(select(model.user_id)))
        assert owners == {kept.id}, model.__tablename__
