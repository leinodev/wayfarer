"""Assets and liabilities, their dated values, and net worth.

What an asset is worth stays here: it is never added to income/expense flows or graph totals.
"""

import logging
import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.api.deps import DbDep, UserDep
from app.core.errors import NotFoundError, field_error
from app.models import Goal, User
from app.repositories.goals import GoalRepo
from app.schemas.link import GoalRef
from modules.finances.deps import FinSettingsDep, FxDep
from modules.finances.models import FinAsset, FinAssetValuation, FinItem, Frequency, ItemKind
from modules.finances.repositories import FinAssetRepo
from modules.finances.schemas import (
    FinAssetFieldOut,
    FinAssetIn,
    FinAssetItemOut,
    FinAssetOut,
    FinAssetTypeOut,
    FinAssetUpdate,
    FinNetWorthOut,
    FinNetWorthPointOut,
    FinNetWorthWarningOut,
    FinValuationIn,
    FinValuationOut,
)
from modules.finances.services.assets import ASSET_TYPES, is_liability, validate_details
from modules.finances.services.fx import FxConverter
from modules.finances.services.recurrence import add_months, monthly_equivalent

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/finances", tags=["finances"])

ZERO = Decimal(0)
HISTORY_MONTHS = 12


@router.get("/asset-types", response_model=list[FinAssetTypeOut])
def list_asset_types() -> list[FinAssetTypeOut]:
    return [
        FinAssetTypeOut(
            type=t.type,
            label=t.label,
            group=t.group,
            liability=t.liability,
            fields=[
                FinAssetFieldOut(
                    key=f.key,
                    label=f.label,
                    type=f.type,
                    options=list(f.options) if f.options else None,
                    hint=f.hint,
                )
                for f in t.fields
            ],
        )
        for t in ASSET_TYPES.values()
    ]


def _check_goal(db: Session, user: User, goal_id: uuid.UUID | None) -> None:
    if goal_id is None:
        return
    try:
        GoalRepo(db, user.id).get(goal_id)
    except NotFoundError as exc:
        raise field_error("Invalid asset", "goal_id", "Goal not found") from exc


def _latest(db: Session, asset_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, FinAssetValuation]:
    if not asset_ids:
        return {}
    rows = db.scalars(
        select(FinAssetValuation)
        .where(FinAssetValuation.asset_id.in_(asset_ids))
        .order_by(FinAssetValuation.asset_id, FinAssetValuation.valued_on.desc())
        .ext(distinct_on(FinAssetValuation.asset_id))
    )
    return {v.asset_id: v for v in rows}


def _monthly(item: FinItem, base: str, fx: FxConverter) -> Decimal | None:
    if item.frequency == Frequency.ONCE:
        return None
    converted = fx.convert(item.amount, item.currency, base, fx.today)
    return None if converted is None else monthly_equivalent(converted, item.frequency)


def _out_many(
    db: Session, user: User, assets: Sequence[FinAsset], base: str, fx: FxConverter
) -> list[FinAssetOut]:
    """Asset rows plus their latest value, goal and items, in a fixed number of queries."""
    if not assets:
        return []
    ids = [a.id for a in assets]
    latest = _latest(db, ids)
    goal_ids = {a.goal_id for a in assets if a.goal_id}
    goals = {
        g.id: g
        for g in db.scalars(select(Goal).where(Goal.user_id == user.id, Goal.id.in_(goal_ids)))
    }
    items: dict[uuid.UUID, list[FinItem]] = defaultdict(list)
    for item in db.scalars(
        select(FinItem)
        .where(
            FinItem.user_id == user.id,
            FinItem.asset_id.in_(ids),
            FinItem.archived_at.is_(None),
        )
        .order_by(FinItem.kind, func.lower(FinItem.title))
    ):
        if item.asset_id is not None:
            items[item.asset_id].append(item)
    currencies = {a.currency for a in assets} | {i.currency for g in items.values() for i in g}
    fx.prepare(fx.today, fx.today, currencies | {base})
    out = []
    for asset in assets:
        valuation = latest.get(asset.id)
        goal = goals.get(asset.goal_id) if asset.goal_id else None
        rows = [(i, _monthly(i, base, fx)) for i in items[asset.id]]
        income = sum((m for i, m in rows if m is not None and i.kind == ItemKind.INCOME), ZERO)
        expense = sum((m for i, m in rows if m is not None and i.kind == ItemKind.EXPENSE), ZERO)
        out.append(
            FinAssetOut(
                id=asset.id,
                type=asset.type,
                liability=is_liability(asset.type),
                name=asset.name,
                currency=asset.currency,
                value=valuation.value if valuation else None,
                value_on=valuation.valued_on if valuation else None,
                value_base=(
                    fx.convert(valuation.value, asset.currency, base, fx.today)
                    if valuation
                    else None
                ),
                acquired_on=asset.acquired_on,
                acquired_price=asset.acquired_price,
                goal_id=asset.goal_id,
                goal=GoalRef.model_validate(goal) if goal else None,
                goal_missing=asset.goal_id is not None and goal is None,
                details=asset.details,
                notes=asset.notes,
                archived=asset.archived_at is not None,
                items=[
                    FinAssetItemOut(
                        id=i.id, kind=i.kind, title=i.title, frequency=i.frequency, monthly_base=m
                    )
                    for i, m in rows
                ],
                monthly_income_base=income,
                monthly_expense_base=expense,
                monthly_net_base=income - expense,
            )
        )
    return out


def _one(db: Session, user: User, asset: FinAsset, base: str, fx: FxConverter) -> FinAssetOut:
    db.flush()
    [out] = _out_many(db, user, [asset], base, fx)
    return out


def _record(db: Session, asset: FinAsset, on: date, value: Decimal) -> FinAssetValuation:
    """Set the asset's value on a day: one valuation per day, so the same day is replaced."""
    found = db.scalar(
        select(FinAssetValuation).where(
            FinAssetValuation.asset_id == asset.id, FinAssetValuation.valued_on == on
        )
    )
    if found is None:
        found = FinAssetValuation(user_id=asset.user_id, asset_id=asset.id, valued_on=on)
        db.add(found)
    found.value = value
    db.flush()
    return found


@router.get("/assets", response_model=list[FinAssetOut])
def list_assets(
    db: DbDep, user: UserDep, settings: FinSettingsDep, fx: FxDep, archived: bool = False
) -> list[FinAssetOut]:
    query = (
        select(FinAsset)
        .where(FinAsset.user_id == user.id)
        .order_by(func.lower(FinAsset.name), FinAsset.created_at)
    )
    if not archived:
        query = query.where(FinAsset.archived_at.is_(None))
    return _out_many(db, user, db.scalars(query).all(), settings.base_currency, fx)


@router.post("/assets", response_model=FinAssetOut, status_code=201)
def create_asset(
    body: FinAssetIn, db: DbDep, user: UserDep, settings: FinSettingsDep, fx: FxDep
) -> FinAssetOut:
    _check_goal(db, user, body.goal_id)
    details = validate_details(body.type, body.details)
    asset = FinAssetRepo(db, user.id).add(
        FinAsset(
            **body.model_dump(exclude={"value", "value_on", "details"}),
            details=details,
        )
    )
    if body.value is not None:
        _record(db, asset, body.value_on or fx.today, body.value)
    logger.info("fin_asset_created", extra={"asset_id": str(asset.id)})
    return _one(db, user, asset, settings.base_currency, fx)


@router.get("/assets/{asset_id}", response_model=FinAssetOut)
def get_asset(
    asset_id: uuid.UUID, db: DbDep, user: UserDep, settings: FinSettingsDep, fx: FxDep
) -> FinAssetOut:
    return _one(db, user, FinAssetRepo(db, user.id).get(asset_id), settings.base_currency, fx)


@router.patch("/assets/{asset_id}", response_model=FinAssetOut)
def update_asset(
    asset_id: uuid.UUID,
    body: FinAssetUpdate,
    db: DbDep,
    user: UserDep,
    settings: FinSettingsDep,
    fx: FxDep,
) -> FinAssetOut:
    asset = FinAssetRepo(db, user.id).get(asset_id)
    changes = body.model_dump(exclude_unset=True)
    for key in ("type", "name", "currency", "notes", "details", "archived", "value", "value_on"):
        if key in changes and changes[key] is None:
            del changes[key]  # these are never cleared
    if "goal_id" in changes:
        _check_goal(db, user, changes["goal_id"])
    value, value_on = changes.pop("value", None), changes.pop("value_on", None)
    details = changes.pop("details", None)
    asset_type = changes.get("type", asset.type)
    if details is not None or asset_type != asset.type:
        asset.details = validate_details(
            asset_type, details if details is not None else asset.details
        )
    if "archived" in changes:
        archived = changes.pop("archived")
        if archived != (asset.archived_at is not None):
            asset.archived_at = datetime.now(UTC) if archived else None
    for key, val in changes.items():
        setattr(asset, key, val)
    if value is not None:
        _record(db, asset, value_on or fx.today, value)
    logger.info("fin_asset_updated", extra={"asset_id": str(asset.id)})
    return _one(db, user, asset, settings.base_currency, fx)


@router.delete("/assets/{asset_id}", status_code=204)
def delete_asset(asset_id: uuid.UUID, db: DbDep, user: UserDep) -> None:
    """Its valuations go with it; the items it generated stay, no longer bound to it."""
    FinAssetRepo(db, user.id).delete(FinAssetRepo(db, user.id).get(asset_id))
    db.expire_all()  # the database cleared fin_items.asset_id; drop stale copies
    logger.info("fin_asset_deleted", extra={"asset_id": str(asset_id)})


# --- valuations ---------------------------------------------------------------------------------


@router.get("/assets/{asset_id}/valuations", response_model=list[FinValuationOut])
def list_valuations(asset_id: uuid.UUID, db: DbDep, user: UserDep) -> list[FinValuationOut]:
    asset = FinAssetRepo(db, user.id).get(asset_id)
    rows = db.scalars(
        select(FinAssetValuation)
        .where(FinAssetValuation.asset_id == asset.id)
        .order_by(FinAssetValuation.valued_on.desc())
    )
    return [FinValuationOut.model_validate(v) for v in rows]


@router.post("/assets/{asset_id}/valuations", response_model=FinValuationOut, status_code=201)
def add_valuation(
    asset_id: uuid.UUID, body: FinValuationIn, db: DbDep, user: UserDep
) -> FinValuationOut:
    asset = FinAssetRepo(db, user.id).get(asset_id)
    valuation = _record(db, asset, body.valued_on, body.value)
    logger.info("fin_valuation_recorded", extra={"asset_id": str(asset.id)})
    return FinValuationOut.model_validate(valuation)


@router.delete("/assets/{asset_id}/valuations/{valuation_id}", status_code=204)
def delete_valuation(
    asset_id: uuid.UUID, valuation_id: uuid.UUID, db: DbDep, user: UserDep
) -> None:
    asset = FinAssetRepo(db, user.id).get(asset_id)
    valuation = db.scalar(
        select(FinAssetValuation).where(
            FinAssetValuation.id == valuation_id, FinAssetValuation.asset_id == asset.id
        )
    )
    if valuation is None:
        raise NotFoundError("Valuation not found")
    db.delete(valuation)
    db.flush()
    logger.info("fin_valuation_deleted", extra={"asset_id": str(asset.id)})


# --- net worth ----------------------------------------------------------------------------------


def history_days(today: date) -> list[date]:
    """The last day of each of the previous 12 months, then today."""
    first = today.replace(day=1)
    ends = [add_months(first, -k) - timedelta(days=1) for k in range(HISTORY_MONTHS - 1, -1, -1)]
    return [*ends, today]


@router.get("/net-worth", response_model=FinNetWorthOut)
def get_net_worth(db: DbDep, user: UserDep, settings: FinSettingsDep, fx: FxDep) -> FinNetWorthOut:
    base, today = settings.base_currency, fx.today
    assets = db.scalars(
        select(FinAsset).where(FinAsset.user_id == user.id, FinAsset.archived_at.is_(None))
    ).all()
    by_id = {a.id: a for a in assets}
    history: dict[uuid.UUID, list[FinAssetValuation]] = defaultdict(list)
    for v in db.scalars(
        select(FinAssetValuation)
        .where(FinAssetValuation.asset_id.in_(by_id))
        .order_by(FinAssetValuation.valued_on)
    ):
        history[v.asset_id].append(v)
    days = history_days(today)
    fx.prepare(days[0], today, {a.currency for a in assets} | {base})

    def totals(on: date) -> tuple[Decimal, Decimal, list[uuid.UUID]]:
        owned, owed, no_rate = ZERO, ZERO, []
        for asset_id, values in history.items():
            known = [v for v in values if v.valued_on <= on]
            if not known:
                continue
            asset = by_id[asset_id]
            converted = fx.convert(known[-1].value, asset.currency, base, on)
            if converted is None:
                no_rate.append(asset_id)
            elif is_liability(asset.type):
                owed += converted
            else:
                owned += converted
        return owned, owed, no_rate

    points = []
    for day in days:
        owned, owed, _ = totals(day)
        points.append(FinNetWorthPointOut(date=day, net=owned - owed))
    owned, owed, no_rate = totals(today)
    logger.info("fin_net_worth_built", extra={"assets": len(assets), "no_rate": len(no_rate)})
    return FinNetWorthOut(
        base_currency=base,
        assets=owned,
        liabilities=owed,
        net=owned - owed,
        unvalued=sum(1 for a in assets if a.id not in history),
        warnings=[FinNetWorthWarningOut(asset_id=str(a), code="no_rate") for a in no_rate],
        history=points,
    )
