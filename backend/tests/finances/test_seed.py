"""Demo data for the module, the seed_demo hook, gc, and the OpenAPI export flag."""

import io
import json
from contextlib import redirect_stdout
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import User
from modules.finances.models import (
    FinAsset,
    FinAssetValuation,
    FinCategory,
    FinItem,
    FinLink,
    FinSettings,
)
from modules.finances.seed import seed
from modules.finances.services.reminders import due_reminders
from scripts import export_openapi
from scripts.seed_demo import seed_modules
from tests.factories import make_goal

TODAY = date(2026, 11, 20)


def count(db: Session, model: type, user: User) -> int:
    return db.scalar(select(func.count()).select_from(model).where(model.user_id == user.id)) or 0


def titles(db: Session, user: User) -> dict[str, FinItem]:
    return {i.title: i for i in db.scalars(select(FinItem).where(FinItem.user_id == user.id))}


def test_seed_creates_the_demo_finances(db: Session, user: User) -> None:
    workout = make_goal(db, user, title="Workout")
    seed(db, user, TODAY)
    items = titles(db, user)
    assert set(items) == {"Salary", "Freelance", "Rent", "Gym", "Phone", "Course fee"}
    assert items["Gym"].goal_id == workout.id
    assert items["Course fee"].goal_id is None  # no "Finish the ML course" goal here
    assert items["Phone"].currency == "USD"
    assert count(db, FinCategory, user) == 3
    assert count(db, FinLink, user) == 3
    assert db.get_one(FinSettings, user.id).base_currency == "EUR"


def test_seed_creates_demo_assets(db: Session, user: User) -> None:
    seed(db, user, TODAY)
    assets = {a.name: a for a in db.scalars(select(FinAsset).where(FinAsset.user_id == user.id))}
    assert set(assets) == {"Main account", "ETF savings", "Student loan"}
    assert assets["Main account"].details == {"institution": "Demo Bank", "last4": "4821"}
    assert (
        count(db, FinAssetValuation, user) == 4
    )  # 3 for the ETF, 1 for the loan; none for the account


def test_seeding_twice_is_idempotent(db: Session, user: User) -> None:
    seed(db, user, TODAY)
    seed(db, user, TODAY)
    assert count(db, FinItem, user) == 6
    assert count(db, FinAsset, user) == 3
    assert count(db, FinCategory, user) == 3
    assert count(db, FinLink, user) == 3


def test_rent_reminds_three_days_ahead(db: Session, user: User) -> None:
    seed(db, user, TODAY)
    rent = titles(db, user)["Rent"]
    due = rent.start_date + timedelta(days=0)
    while due <= TODAY:
        due = due.replace(month=due.month % 12 + 1, year=due.year + (due.month == 12))
    # Earlier unpaid months are overdue too; the upcoming one shows three days ahead.
    reminders = due_reminders([rent], {}, due - timedelta(days=3))
    assert [r.days for r in reminders if r.occurs_on == due] == [3]


def test_seed_modules_collects_orphans_then_seeds(db: Session, user: User) -> None:
    gone = User(email="gone@example.com", password_hash="x", display_name="Gone")
    db.add(gone)
    db.flush()
    seed(db, gone, TODAY)
    gone_id = gone.id
    db.delete(gone)
    db.flush()
    seed_modules(db, user, TODAY, ["finances"])
    assert (
        db.scalar(select(func.count()).select_from(FinItem).where(FinItem.user_id == gone_id)) == 0
    )
    assert count(db, FinItem, user) == 6


def test_openapi_export_includes_modules_only_when_asked() -> None:
    def paths(argv: list[str]) -> set[str]:
        out = io.StringIO()
        with redirect_stdout(out):
            export_openapi.main(argv)
        return set(json.loads(out.getvalue())["paths"])

    assert not any(p.startswith("/api/finances") for p in paths([]))
    assert "/api/finances/items" in paths(["--modules", "finances"])
