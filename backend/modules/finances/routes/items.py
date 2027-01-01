"""Incomes and expenses: the core records of the module."""

import logging
import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, date, datetime

from fastapi import APIRouter
from sqlalchemy import delete, exists, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import DbDep, UserDep
from app.core.entities import Entities, EntitiesDep
from app.core.errors import NotFoundError, field_error
from app.models import Goal, User
from app.repositories.goals import GoalRepo
from app.schemas.link import GoalRef
from modules.finances.deps import FinSettingsDep, FxDep
from modules.finances.models import (
    CategoryScope,
    FinAsset,
    FinCategory,
    FinItem,
    FinItemCategory,
    FinLink,
    Frequency,
    ItemKind,
)
from modules.finances.repositories import FinItemRepo
from modules.finances.schemas import (
    FinAssetRef,
    FinCategoryRef,
    FinItemIn,
    FinItemOut,
    FinItemUpdate,
    FinLinkRef,
)
from modules.finances.services.assets import is_liability
from modules.finances.services.fields import validate_field_values
from modules.finances.services.fx import FxConverter
from modules.finances.services.recurrence import add_months, monthly_equivalent, occurrences
from modules.finances.services.trips import (
    check_trips,
    prune_item_trips,
    set_item_trips,
    trips_by_item,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/finances/items", tags=["finances"])


def _categories(
    db: Session, user: User, ids: Sequence[uuid.UUID], kind: ItemKind
) -> list[FinCategory]:
    if not ids:
        return []
    found = db.scalars(
        select(FinCategory)
        .where(FinCategory.user_id == user.id, FinCategory.id.in_(ids))
        .options(selectinload(FinCategory.fields))
        .execution_options(populate_existing=True)  # never validate against a stale field list
    ).all()
    if len(found) != len(set(ids)):
        raise field_error("Invalid item", "category_ids", "Category not found")
    for category in found:
        if category.applies_to not in (CategoryScope.BOTH, CategoryScope(kind.value)):
            raise field_error(
                "Invalid item", "category_ids", f"{category.name} is not for {kind.value}s"
            )
    return list(found)


def _check_goal(db: Session, user: User, goal_id: uuid.UUID | None) -> None:
    if goal_id is None:
        return
    try:
        GoalRepo(db, user.id).get(goal_id)
    except NotFoundError as exc:
        raise field_error("Invalid item", "goal_id", "Goal not found") from exc


def _check_asset(db: Session, user: User, asset_id: uuid.UUID | None) -> None:
    if asset_id is None:
        return
    found = db.scalar(
        select(FinAsset.id).where(FinAsset.id == asset_id, FinAsset.user_id == user.id)
    )
    if found is None:
        raise field_error("Invalid item", "asset_id", "Asset not found")


def _set_categories(db: Session, user: User, item: FinItem, ids: Sequence[uuid.UUID]) -> None:
    db.execute(delete(FinItemCategory).where(FinItemCategory.item_id == item.id))
    db.add_all(FinItemCategory(user_id=user.id, item_id=item.id, category_id=cid) for cid in ids)
    db.flush()


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _next_occurrence(item: FinItem, today: date) -> date | None:
    found = occurrences(
        item.frequency, item.start_date, item.end_date, today, add_months(today, 13), cap=1
    )
    return found[0] if found else None


def _out_many(
    db: Session,
    user: User,
    items: Sequence[FinItem],
    base: str,
    fx: FxConverter,
    entities: Entities,
) -> list[FinItemOut]:
    """Item rows plus everything shown with them, in a fixed number of queries."""
    if not items:
        return []
    ids = [i.id for i in items]
    trips = trips_by_item(entities, db, user.id, ids)
    goal_ids = {i.goal_id for i in items if i.goal_id}
    goals = {
        g.id: g
        for g in db.scalars(select(Goal).where(Goal.user_id == user.id, Goal.id.in_(goal_ids)))
    }
    asset_ids = {i.asset_id for i in items if i.asset_id}
    assets = {
        a.id: FinAssetRef(id=a.id, name=a.name, type=a.type, liability=is_liability(a.type))
        for a in db.scalars(
            select(FinAsset).where(FinAsset.user_id == user.id, FinAsset.id.in_(asset_ids))
        )
    }
    funded_by: dict[uuid.UUID, list[FinLinkRef]] = defaultdict(list)
    funds: dict[uuid.UUID, list[FinLinkRef]] = defaultdict(list)
    links = db.scalars(
        select(FinLink).where(
            FinLink.user_id == user.id,
            or_(FinLink.income_id.in_(ids), FinLink.expense_id.in_(ids)),
        )
    ).all()
    other_ids = {lk.income_id for lk in links} | {lk.expense_id for lk in links}
    rows = db.execute(select(FinItem.id, FinItem.title).where(FinItem.id.in_(other_ids)))
    titles = {item_id: title for item_id, title in rows}
    for lk in links:
        funded_by[lk.expense_id].append(
            FinLinkRef(
                link_id=lk.id,
                id=lk.income_id,
                title=titles.get(lk.income_id, ""),
                share_pct=lk.share_pct,
                amount=lk.amount,
            )
        )
        funds[lk.income_id].append(
            FinLinkRef(
                link_id=lk.id,
                id=lk.expense_id,
                title=titles.get(lk.expense_id, ""),
                share_pct=lk.share_pct,
                amount=lk.amount,
            )
        )
    today = fx.today
    fx.prepare(today, today, {i.currency for i in items} | {base})
    out = []
    for item in items:
        goal = goals.get(item.goal_id) if item.goal_id else None
        amount_base = fx.convert(item.amount, item.currency, base, today)
        monthly = (
            None
            if amount_base is None or item.frequency == Frequency.ONCE
            else monthly_equivalent(amount_base, item.frequency)
        )
        out.append(
            FinItemOut(
                id=item.id,
                kind=item.kind,
                title=item.title,
                amount=item.amount,
                currency=item.currency,
                frequency=item.frequency,
                start_date=item.start_date,
                end_date=item.end_date,
                reminder_days=list(item.reminder_days),
                goal_id=item.goal_id,
                goal=GoalRef.model_validate(goal) if goal else None,
                goal_missing=item.goal_id is not None and goal is None,
                asset_id=item.asset_id,
                asset=assets.get(item.asset_id) if item.asset_id else None,
                notes=item.notes,
                field_values=item.field_values,
                archived=item.archived_at is not None,
                categories=[FinCategoryRef.model_validate(c) for c in item.categories],
                trips=trips.get(item.id, []),
                funded_by=funded_by[item.id],
                funds=funds[item.id],
                next_occurrence=_next_occurrence(item, today),
                amount_base=amount_base,
                monthly_base=monthly,
            )
        )
    return out


def _load(db: Session, user: User, item_id: uuid.UUID) -> FinItem:
    return FinItemRepo(db, user.id).get(item_id, selectinload(FinItem.categories))


def _fresh(db: Session, user: User, item_id: uuid.UUID) -> FinItem:
    db.flush()
    db.expire_all()
    return _load(db, user, item_id)


@router.get("", response_model=list[FinItemOut])
def list_items(
    db: DbDep,
    user: UserDep,
    settings: FinSettingsDep,
    fx: FxDep,
    kind: ItemKind | None = None,
    category_id: uuid.UUID | None = None,
    goal_id: uuid.UUID | None = None,
    asset_id: uuid.UUID | None = None,
    q: str | None = None,
    archived: bool = False,
    *,
    entities: EntitiesDep,
) -> list[FinItemOut]:
    query = (
        select(FinItem)
        .where(FinItem.user_id == user.id)
        .options(selectinload(FinItem.categories))
        .order_by(FinItem.kind, func.lower(FinItem.title), FinItem.created_at)
    )
    if kind is not None:
        query = query.where(FinItem.kind == kind)
    if goal_id is not None:
        query = query.where(FinItem.goal_id == goal_id)
    if asset_id is not None:
        query = query.where(FinItem.asset_id == asset_id)
    if category_id is not None:
        query = query.where(
            exists().where(
                FinItemCategory.item_id == FinItem.id, FinItemCategory.category_id == category_id
            )
        )
    if q and q.strip():
        query = query.where(FinItem.title.ilike(f"%{_escape_like(q.strip())}%", escape="\\"))
    if not archived:
        query = query.where(FinItem.archived_at.is_(None))
    items = db.scalars(query).all()
    return _out_many(db, user, items, settings.base_currency, fx, entities)


@router.post("", response_model=FinItemOut, status_code=201)
def create_item(
    body: FinItemIn,
    db: DbDep,
    user: UserDep,
    settings: FinSettingsDep,
    fx: FxDep,
    entities: EntitiesDep,
) -> FinItemOut:
    categories = _categories(db, user, body.category_ids, body.kind)
    _check_goal(db, user, body.goal_id)
    _check_asset(db, user, body.asset_id)
    check_trips(entities, db, user.id, body.trip_ids)
    values = validate_field_values((f for c in categories for f in c.fields), body.field_values)
    item = FinItemRepo(db, user.id).add(
        FinItem(
            **body.model_dump(exclude={"category_ids", "field_values", "trip_ids"}),
            field_values=values,
        )
    )
    _set_categories(db, user, item, body.category_ids)
    set_item_trips(db, user.id, item.id, body.trip_ids)
    logger.info(
        "fin_item_created",
        extra={
            "item_id": str(item.id),
            "categories": len(categories),
            "trips": len(body.trip_ids),
        },
    )
    [out] = _out_many(db, user, [_fresh(db, user, item.id)], settings.base_currency, fx, entities)
    return out


@router.get("/{item_id}", response_model=FinItemOut)
def get_item(
    item_id: uuid.UUID,
    db: DbDep,
    user: UserDep,
    settings: FinSettingsDep,
    fx: FxDep,
    entities: EntitiesDep,
) -> FinItemOut:
    [out] = _out_many(db, user, [_load(db, user, item_id)], settings.base_currency, fx, entities)
    return out


@router.patch("/{item_id}", response_model=FinItemOut)
def update_item(
    item_id: uuid.UUID,
    body: FinItemUpdate,
    db: DbDep,
    user: UserDep,
    settings: FinSettingsDep,
    fx: FxDep,
    entities: EntitiesDep,
) -> FinItemOut:
    item = _load(db, user, item_id)
    changes = body.model_dump(exclude_unset=True)
    for key in (
        "kind",
        "title",
        "amount",
        "currency",
        "frequency",
        "start_date",
        "reminder_days",
        "notes",
        "archived",
    ):
        if key in changes and changes[key] is None:
            del changes[key]  # these are never cleared
    kind = changes.get("kind", item.kind)
    if kind != item.kind:
        linked = db.scalar(
            select(exists().where(or_(FinLink.income_id == item.id, FinLink.expense_id == item.id)))
        )
        if linked:
            raise field_error("Invalid item", "kind", "Remove its connections first")
    start = changes.get("start_date", item.start_date)
    end = changes.get("end_date", item.end_date)
    if end is not None and end < start:
        raise field_error(
            "Invalid item", "end_date", "The end date cannot be before the start date"
        )
    if "goal_id" in changes:
        _check_goal(db, user, changes["goal_id"])
    if "asset_id" in changes:
        _check_asset(db, user, changes["asset_id"])
    trip_ids = changes.pop("trip_ids", None)
    if trip_ids is not None:
        check_trips(entities, db, user.id, trip_ids)
        set_item_trips(db, user.id, item.id, trip_ids)
    else:
        prune_item_trips(entities, db, user.id, item.id)
    category_ids = changes.pop("category_ids", None)
    values = changes.pop("field_values", None)
    if category_ids is not None or values is not None or "kind" in changes:
        ids = category_ids if category_ids is not None else [c.id for c in item.categories]
        categories = _categories(db, user, ids, kind)
        item.field_values = validate_field_values(
            (f for c in categories for f in c.fields),
            values if values is not None else item.field_values,
        )
        if category_ids is not None:
            _set_categories(db, user, item, category_ids)
    if "archived" in changes:
        archived = changes.pop("archived")
        if archived != (item.archived_at is not None):
            item.archived_at = datetime.now(UTC) if archived else None
    for key, value in changes.items():
        setattr(item, key, value)
    logger.info("fin_item_updated", extra={"item_id": str(item.id)})
    [out] = _out_many(db, user, [_fresh(db, user, item.id)], settings.base_currency, fx, entities)
    return out


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: uuid.UUID, db: DbDep, user: UserDep) -> None:
    FinItemRepo(db, user.id).delete(_load(db, user, item_id))
    logger.info("fin_item_deleted", extra={"item_id": str(item_id)})
