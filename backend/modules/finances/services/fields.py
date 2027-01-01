"""Validation of the custom field values an item carries for its categories' fields."""

import math
from collections.abc import Iterable, Sequence
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol
from urllib.parse import urlparse

from app.core.errors import ValidationAppError
from modules.finances.models import FieldType, FinCategoryField

MAX_TEXT = 500
MAX_URL = 2000
MAX_KEYS = 100


def _bad(field_id: str, msg: str) -> ValidationAppError:
    detail = {"loc": ["body", "field_values", field_id], "msg": msg, "type": "value_error"}
    return ValidationAppError("Invalid item", details=[detail])


def _number(value: Any) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


class FieldSpec(Protocol):
    """What a value is checked against: a category field or a built-in asset field."""

    @property
    def type(self) -> FieldType: ...
    @property
    def options(self) -> Sequence[str] | None: ...


def check_value(field: FieldSpec, value: Any) -> str | None:
    """None if `value` fits the field, else a message for the user."""
    match field.type:
        case FieldType.TEXT:
            if not isinstance(value, str) or len(value) > MAX_TEXT:
                return f"Text of at most {MAX_TEXT} characters"
        case FieldType.NUMBER:
            if _number(value) is None:
                return "Must be a number"
        case FieldType.MONEY:
            number = _number(value)
            if number is None or number < 0:
                return "Must be an amount of zero or more"
        case FieldType.DATE:
            try:
                date.fromisoformat(value)
            except (TypeError, ValueError):
                return "Must be a date (YYYY-MM-DD)"
        case FieldType.SELECT:
            if value not in (field.options or []):
                return "Must be one of the options"
        case FieldType.BOOLEAN:
            if not isinstance(value, bool):
                return "Must be true or false"
        case FieldType.URL:
            parsed = urlparse(value) if isinstance(value, str) else None
            if (
                parsed is None
                or len(value) > MAX_URL
                or parsed.scheme not in ("http", "https")
                or not parsed.netloc
            ):
                return "Must be an http(s) link"
    if isinstance(value, float) and not math.isfinite(value):
        return "Must be a finite number"
    return None


def validate_field_values(
    fields: Iterable[FinCategoryField], values: dict[str, Any]
) -> dict[str, Any]:
    """Keep only values of the item's own fields, type-checked; every required field present.

    Empty values (None or "") count as absent.
    """
    if len(values) > MAX_KEYS:
        raise _bad("", f"At most {MAX_KEYS} values")
    out: dict[str, Any] = {}
    for field in fields:
        key = str(field.id)
        value = values.get(key)
        if value is None or value == "":
            if field.required:
                raise _bad(key, f"{field.label} is required")
            continue
        message = check_value(field, value)
        if message is not None:
            raise _bad(key, message)
        out[key] = value
    return out
