from datetime import date
from typing import Any

from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert

from app.models import DailyCheckin
from app.repositories.base import UserScopedRepo


class CheckinRepo(UserScopedRepo[DailyCheckin]):
    model = DailyCheckin
    label = "Check-in"

    def upsert(self, day: date, fields: dict[str, Any]) -> DailyCheckin:
        """Replace the whole check-in for the day (omitted fields become empty)."""
        ins = insert(DailyCheckin).values(user_id=self.user_id, checkin_date=day, **fields)
        stmt = ins.on_conflict_do_update(
            index_elements=[DailyCheckin.user_id, DailyCheckin.checkin_date],
            set_={**{k: getattr(ins.excluded, k) for k in fields}, "updated_at": func.now()},
        ).returning(DailyCheckin)
        checkin: DailyCheckin = self.db.scalars(
            stmt, execution_options={"populate_existing": True}
        ).one()
        return checkin

    def get_on(self, day: date) -> DailyCheckin | None:
        return self.db.scalar(self._select().where(DailyCheckin.checkin_date == day))

    def list_range(self, start: date, end: date) -> list[DailyCheckin]:
        stmt = (
            self._select()
            .where(DailyCheckin.checkin_date >= start, DailyCheckin.checkin_date <= end)
            .order_by(DailyCheckin.checkin_date)
        )
        return list(self.db.scalars(stmt))

    def delete_on(self, day: date) -> bool:
        result = self.db.execute(
            delete(DailyCheckin).where(
                DailyCheckin.user_id == self.user_id, DailyCheckin.checkin_date == day
            )
        )
        self.db.expire_all()
        return bool(result.rowcount)  # type: ignore[attr-defined]
