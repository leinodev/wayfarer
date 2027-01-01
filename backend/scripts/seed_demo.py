"""Demo account with ~5 months of realistic history and deliberately planted patterns.

    make seed        # APP_ENV=dev only

Log in as demo@example.com / demo-password-123. The goals, history and planted patterns come
from app.services.demo (the same generators give any account its "Sample" topic); see there
for what tests/api/test_seed_insights.py expects the insights engine to find.
"""

import os
import sys
from collections.abc import Sequence
from datetime import UTC, date, datetime

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import GoalGroup, User
from app.services.demo import plant_history

DEMO_EMAIL = "demo@example.com"  # not .local: email validation rejects reserved names
DEMO_PASSWORD = "demo-password-123"  # noqa: S105 (public demo credential)
HISTORY_DAYS = 150


def seed_demo(db: Session, today: date) -> User:
    """Recreate the demo user from scratch. Flushes only; the caller commits."""
    db.execute(delete(User).where(User.email == DEMO_EMAIL))
    user = User(
        email=DEMO_EMAIL,
        password_hash=hash_password(DEMO_PASSWORD),
        display_name="Demo",
        timezone="Europe/Berlin",
        email_verified_at=datetime.now(UTC),
        onboarded_at=datetime.now(UTC),
    )
    db.add(user)
    db.flush()

    def group(name: str, color: str, order: int) -> GoalGroup:
        g = GoalGroup(user_id=user.id, name=name, color=color, sort_order=order)
        db.add(g)
        return g

    topics = {
        "internship": group("Internship", "sky", 0),
        "health": group("Health", "rose", 1),
        "study": group("Study", "violet", 2),
    }
    db.flush()
    plant_history(db, user, today, topics, HISTORY_DAYS)
    return user


def seed_modules(db: Session, user: User, today: date, module_ids: Sequence[str]) -> None:
    """Let each enabled module drop rows orphaned by the recreated user, then seed its own."""
    from app.core.modules import load_modules

    for spec in load_modules(module_ids):
        if spec.gc is not None:
            spec.gc(db)
        if spec.seed is not None:
            spec.seed(db, user, today)
    db.flush()


def main() -> None:
    from app.core.config import get_settings
    from app.core.dates import user_today
    from app.db.session import SessionLocal

    if os.environ.get("APP_ENV", get_settings().app_env) != "dev":
        sys.exit("Refusing to seed: APP_ENV must be 'dev'.")
    with SessionLocal() as db:
        today = user_today("Europe/Berlin")
        user = seed_demo(db, today)
        db.commit()
        seed_modules(db, user, today, get_settings().module_list)
        db.commit()
    print(f"Seeded {DEMO_EMAIL} / {DEMO_PASSWORD}")  # noqa: T201


if __name__ == "__main__":
    main()
