"""User-defined categories ("classes" of items) and the typed fields they add to items."""

import logging
import re
import uuid
from typing import cast

from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import DbDep, UserDep
from app.core.errors import ConflictError, NotFoundError, field_error
from app.models import User
from app.schemas.group import GroupColor
from modules.finances.models import FinCategory, FinCategoryField, FinItemCategory
from modules.finances.repositories import FinCategoryRepo, strip_field_values
from modules.finances.schemas import (
    MAX_FIELDS_PER_CATEGORY,
    FinCategoryIn,
    FinCategoryOut,
    FinCategoryUpdate,
    FinFieldIn,
    FinFieldOut,
    FinFieldUpdate,
    check_options,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/finances/categories", tags=["finances"])


def _load(db: Session, user: User, category_id: uuid.UUID) -> FinCategory:
    return FinCategoryRepo(db, user.id).get(category_id, selectinload(FinCategory.fields))


def _counts(db: Session, user: User) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(FinItemCategory.category_id, func.count())
        .where(FinItemCategory.user_id == user.id)
        .group_by(FinItemCategory.category_id)
    )
    return {category_id: count for category_id, count in rows}


def _out(category: FinCategory, count: int) -> FinCategoryOut:
    return FinCategoryOut(
        id=category.id,
        name=category.name,
        color=cast(GroupColor, category.color),  # validated on the way in
        applies_to=category.applies_to,
        default_frequency=category.default_frequency,
        default_reminder_days=category.default_reminder_days,
        sort_order=category.sort_order,
        fields=[FinFieldOut.model_validate(f) for f in category.fields],
        item_count=count,
    )


def _check_name(db: Session, user: User, name: str, exclude: uuid.UUID | None = None) -> None:
    other = db.scalar(
        select(FinCategory).where(
            FinCategory.user_id == user.id, func.lower(FinCategory.name) == name.lower()
        )
    )
    if other is not None and other.id != exclude:
        raise ConflictError(f"You already have a category called {other.name}")


def _refreshed(db: Session, user: User, category: FinCategory) -> FinCategoryOut:
    db.flush()
    db.expire(category)
    fresh = _load(db, user, category.id)
    return _out(fresh, _counts(db, user).get(fresh.id, 0))


@router.get("", response_model=list[FinCategoryOut])
def list_categories(db: DbDep, user: UserDep) -> list[FinCategoryOut]:
    counts = _counts(db, user)
    categories = db.scalars(
        select(FinCategory)
        .where(FinCategory.user_id == user.id)
        .options(selectinload(FinCategory.fields))
        .order_by(FinCategory.sort_order, func.lower(FinCategory.name))
    )
    return [_out(c, counts.get(c.id, 0)) for c in categories]


@router.post("", response_model=FinCategoryOut, status_code=201)
def create_category(body: FinCategoryIn, db: DbDep, user: UserDep) -> FinCategoryOut:
    _check_name(db, user, body.name)
    position = db.scalar(
        select(func.count()).select_from(FinCategory).where(FinCategory.user_id == user.id)
    )
    category = FinCategoryRepo(db, user.id).add(
        FinCategory(**body.model_dump(), sort_order=position or 0)
    )
    logger.info("fin_category_created", extra={"category_id": str(category.id)})
    return _refreshed(db, user, category)


@router.patch("/{category_id}", response_model=FinCategoryOut)
def update_category(
    category_id: uuid.UUID, body: FinCategoryUpdate, db: DbDep, user: UserDep
) -> FinCategoryOut:
    category = _load(db, user, category_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("name"):
        _check_name(db, user, changes["name"], exclude=category.id)
    for key in ("name", "color", "applies_to", "sort_order"):
        if changes.get(key) is None:
            changes.pop(key, None)  # these are never cleared
    for key, value in changes.items():
        setattr(category, key, value)
    return _refreshed(db, user, category)


@router.delete("/{category_id}", status_code=204)
def delete_category(category_id: uuid.UUID, db: DbDep, user: UserDep) -> None:
    category = _load(db, user, category_id)
    stripped = strip_field_values(db, user.id, [f.id for f in category.fields])
    FinCategoryRepo(db, user.id).delete(category)
    logger.info("fin_category_deleted", extra={"category_id": str(category_id), "items": stripped})


def _slug(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:36] or "field"


@router.post("/{category_id}/fields", response_model=FinFieldOut, status_code=201)
def add_field(category_id: uuid.UUID, body: FinFieldIn, db: DbDep, user: UserDep) -> FinFieldOut:
    category = _load(db, user, category_id)
    if len(category.fields) >= MAX_FIELDS_PER_CATEGORY:
        raise field_error(
            "Invalid field", "label", f"A category has at most {MAX_FIELDS_PER_CATEGORY} fields"
        )
    taken = {f.key for f in category.fields}
    base = key = _slug(body.label)
    n = 2
    while key in taken:
        key, n = f"{base}-{n}", n + 1
    field = FinCategoryField(
        user_id=user.id,
        category_id=category.id,
        key=key,
        label=body.label,
        type=body.type,
        options=body.options,
        required=body.required,
        sort_order=len(category.fields),
    )
    db.add(field)
    db.flush()
    return FinFieldOut.model_validate(field)


def _field(
    db: Session, user: User, category_id: uuid.UUID, field_id: uuid.UUID
) -> FinCategoryField:
    field = db.scalar(
        select(FinCategoryField).where(
            FinCategoryField.id == field_id,
            FinCategoryField.category_id == category_id,
            FinCategoryField.user_id == user.id,
        )
    )
    if field is None:
        raise NotFoundError("Field not found")
    return field


@router.patch("/{category_id}/fields/{field_id}", response_model=FinFieldOut)
def update_field(
    category_id: uuid.UUID, field_id: uuid.UUID, body: FinFieldUpdate, db: DbDep, user: UserDep
) -> FinFieldOut:
    field = _field(db, user, category_id, field_id)
    changes = body.model_dump(exclude_unset=True)
    if "options" in changes:
        try:
            check_options(field.type, changes["options"])
        except ValueError as exc:
            raise field_error("Invalid field", "options", str(exc)) from exc
    for key, value in changes.items():
        if value is not None or key == "options":
            setattr(field, key, value)
    db.flush()
    return FinFieldOut.model_validate(field)


@router.delete("/{category_id}/fields/{field_id}", status_code=204)
def delete_field(category_id: uuid.UUID, field_id: uuid.UUID, db: DbDep, user: UserDep) -> None:
    field = _field(db, user, category_id, field_id)
    strip_field_values(db, user.id, [field.id])
    db.delete(field)
    db.flush()
