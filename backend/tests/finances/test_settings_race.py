"""Two first requests of a new user race to create the settings row; neither may fail."""

from unittest.mock import patch

from sqlalchemy import insert
from sqlalchemy.orm import Session

from app.models import User
from modules.finances.deps import get_fin_settings
from modules.finances.models import FinSettings


def test_settings_row_created_by_a_parallel_request_is_reused(db: Session, user: User) -> None:
    # The parallel request inserted the row after this one looked and found nothing.
    db.execute(insert(FinSettings).values(user_id=user.id, base_currency="USD"))
    real_get = db.get
    calls = {"n": 0}

    def first_miss(entity, ident, **kw):  # type: ignore[no-untyped-def]
        calls["n"] += 1
        return None if calls["n"] == 1 else real_get(entity, ident, **kw)

    with patch.object(db, "get", side_effect=first_miss):
        settings = get_fin_settings(db, user)
    assert settings.user_id == user.id
    assert settings.base_currency == "USD"


def test_settings_row_is_created_once_for_a_new_user(db: Session, user: User) -> None:
    first = get_fin_settings(db, user)
    second = get_fin_settings(db, user)
    assert first.base_currency == "EUR"
    assert first is second
