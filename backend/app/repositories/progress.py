import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.sql.dml import ReturningInsert

from app.models import ProgressEntry
from app.repositories.base import UserScopedRepo

_UPSERT_KEY = [ProgressEntry.goal_id, ProgressEntry.entry_date]


class ProgressRepo(UserScopedRepo[ProgressEntry]):
    """Progress entries are keyed by (goal, day). Callers must verify the goal belongs to
    the user first (GoalRepo.get), since rows here are addressed by goal_id."""

    model = ProgressEntry
    label = "Entry"

    def _returning_one(self, stmt: ReturningInsert[ProgressEntry]) -> ProgressEntry:
        entry: ProgressEntry = self.db.scalars(
            stmt, execution_options={"populate_existing": True}
        ).one()
        return entry

    def upsert(
        self, goal_id: uuid.UUID, day: date, value: Decimal, note: str | None
    ) -> ProgressEntry:
        ins = insert(ProgressEntry).values(
            user_id=self.user_id, goal_id=goal_id, entry_date=day, value=value, note=note
        )
        stmt = ins.on_conflict_do_update(
            index_elements=_UPSERT_KEY,
            set_={
                "value": ins.excluded.value,
                "note": ins.excluded.note,
                "updated_at": func.now(),
            },
        ).returning(ProgressEntry)
        return self._returning_one(stmt)

    def increment(
        self, goal_id: uuid.UUID, day: date, delta: Decimal, note: str | None
    ) -> ProgressEntry | None:
        """Atomically add `delta` (floored at 0) to the day. Returns None if the day ends at 0,
        in which case the row is removed so empty days stay empty."""
        ins = insert(ProgressEntry).values(
            user_id=self.user_id,
            goal_id=goal_id,
            entry_date=day,
            value=max(delta, Decimal(0)),
            note=note,
        )
        stmt = ins.on_conflict_do_update(
            index_elements=_UPSERT_KEY,
            set_={
                "value": func.greatest(0, ProgressEntry.value + delta),
                "note": func.coalesce(ins.excluded.note, ProgressEntry.note),
                "updated_at": func.now(),
            },
        ).returning(ProgressEntry)
        entry = self._returning_one(stmt)
        if entry.value == 0:
            self.delete_on(goal_id, day)
            return None
        return entry

    def delete_on(self, goal_id: uuid.UUID, day: date) -> bool:
        result = self.db.execute(
            delete(ProgressEntry).where(
                ProgressEntry.user_id == self.user_id,
                ProgressEntry.goal_id == goal_id,
                ProgressEntry.entry_date == day,
            )
        )
        self.db.expire_all()
        return bool(result.rowcount)  # type: ignore[attr-defined]

    def list_range(self, goal_id: uuid.UUID, start: date, end: date) -> list[ProgressEntry]:
        stmt = (
            self._select()
            .where(
                ProgressEntry.goal_id == goal_id,
                ProgressEntry.entry_date >= start,
                ProgressEntry.entry_date <= end,
            )
            .order_by(ProgressEntry.entry_date.desc())
        )
        return list(self.db.scalars(stmt))
