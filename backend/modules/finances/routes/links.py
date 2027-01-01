"""Funding connections: which incomes pay for which expenses."""

import logging
import uuid

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import DbDep, UserDep
from app.core.errors import ConflictError, field_error
from app.models import User
from modules.finances.deps import FinSettingsDep, FxDep
from modules.finances.models import FinItem, FinLink, Frequency, ItemKind
from modules.finances.repositories import FinLinkRepo
from modules.finances.schemas import FinLinkIn, FinLinkOut, FinLinkUpdate
from modules.finances.services.allocation import allocate
from modules.finances.services.fx import FxConverter
from modules.finances.services.recurrence import monthly_equivalent

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/finances/links", tags=["finances"])


def _side(db: Session, user: User, item_id: uuid.UUID, kind: ItemKind, field: str) -> FinItem:
    item = db.scalar(select(FinItem).where(FinItem.id == item_id, FinItem.user_id == user.id))
    if item is None or item.kind != kind:
        raise field_error("Invalid connection", field, f"Choose one of your {kind.value}s")
    return item


def _out(db: Session, link: FinLink, base: str, fx: FxConverter) -> FinLinkOut:
    income, expense = db.get_one(FinItem, link.income_id), db.get_one(FinItem, link.expense_id)
    allocation = None
    if Frequency.ONCE not in (income.frequency, expense.frequency):
        fx.prepare(fx.today, fx.today, {expense.currency, base})
        per_occurrence = allocate(expense.amount, link.share_pct, link.amount)
        converted = fx.convert(per_occurrence, expense.currency, base, fx.today)
        if converted is not None:
            allocation = monthly_equivalent(converted, expense.frequency)
    return FinLinkOut(
        id=link.id,
        income_id=link.income_id,
        expense_id=link.expense_id,
        share_pct=link.share_pct,
        amount=link.amount,
        allocation=allocation,
    )


@router.post("", response_model=FinLinkOut, status_code=201)
def create_link(
    body: FinLinkIn, db: DbDep, user: UserDep, settings: FinSettingsDep, fx: FxDep
) -> FinLinkOut:
    income = _side(db, user, body.income_id, ItemKind.INCOME, "income_id")
    expense = _side(db, user, body.expense_id, ItemKind.EXPENSE, "expense_id")
    duplicate = db.scalar(
        select(FinLink.id).where(FinLink.income_id == income.id, FinLink.expense_id == expense.id)
    )
    if duplicate is not None:
        raise ConflictError("These two are already connected")
    link = FinLinkRepo(db, user.id).add(FinLink(**body.model_dump()))
    logger.info("fin_link_created", extra={"link_id": str(link.id)})
    return _out(db, link, settings.base_currency, fx)


@router.patch("/{link_id}", response_model=FinLinkOut)
def update_link(
    link_id: uuid.UUID,
    body: FinLinkUpdate,
    db: DbDep,
    user: UserDep,
    settings: FinSettingsDep,
    fx: FxDep,
) -> FinLinkOut:
    link = FinLinkRepo(db, user.id).get(link_id)
    changes = body.model_dump(exclude_unset=True)
    share = changes.get("share_pct", link.share_pct)
    amount = changes.get("amount", link.amount)
    if share is not None and amount is not None:
        raise field_error("Invalid connection", "amount", "Set a share or an amount, not both")
    link.share_pct, link.amount = share, amount
    db.flush()
    return _out(db, link, settings.base_currency, fx)


@router.delete("/{link_id}", status_code=204)
def delete_link(link_id: uuid.UUID, db: DbDep, user: UserDep) -> None:
    repo = FinLinkRepo(db, user.id)
    repo.delete(repo.get(link_id))
    logger.info("fin_link_deleted", extra={"link_id": str(link_id)})
