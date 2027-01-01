import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import selectinload

from app.core.errors import NotFoundError
from app.models import Artefact, ArtefactFile, ArtefactFileStatus, ArtefactRef
from app.repositories.base import UserScopedRepo
from app.services.wikilinks import WikiLink


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class ArtefactRepo(UserScopedRepo[Artefact]):
    model = Artefact
    label = "Artefact"

    def get_with_files(self, artefact_id: uuid.UUID) -> Artefact:
        stmt = (
            self._select()
            .where(Artefact.id == artefact_id)
            .options(selectinload(Artefact.files))
            .execution_options(populate_existing=True)
        )
        artefact = self.db.scalar(stmt)
        if artefact is None:
            raise NotFoundError("Artefact not found")
        return artefact

    def find_by_key(self, key: str) -> Artefact | None:
        return self.db.scalar(self._select().where(func.lower(Artefact.title) == key))

    def ids_by_keys(self, keys: Sequence[str]) -> dict[str, uuid.UUID]:
        if not keys:
            return {}
        rows = self.db.execute(
            select(func.lower(Artefact.title), Artefact.id).where(
                Artefact.user_id == self.user_id, func.lower(Artefact.title).in_(keys)
            )
        )
        return {key: artefact_id for key, artefact_id in rows}

    def list_filtered(
        self,
        goal_id: uuid.UUID | None = None,
        q: str | None = None,
        unattached: bool = False,
        limit: int = 200,
    ) -> list[Artefact]:
        stmt = self._select()
        if goal_id is not None:
            stmt = stmt.where(Artefact.goal_id == goal_id)
        if unattached:
            stmt = stmt.where(Artefact.goal_id.is_(None))
        if q:
            pattern = f"%{_escape_like(q)}%"
            stmt = stmt.where(
                or_(
                    Artefact.title.ilike(pattern, escape="\\"),
                    Artefact.body.ilike(pattern, escape="\\"),
                )
            )
        stmt = stmt.order_by(Artefact.updated_at.desc(), Artefact.title).limit(limit)
        return list(self.db.scalars(stmt))

    def for_goals(self, goal_ids: Sequence[uuid.UUID]) -> list[Artefact]:
        if not goal_ids:
            return []
        stmt = (
            self._select()
            .where(Artefact.goal_id.in_(goal_ids))
            .order_by(Artefact.updated_at.desc(), Artefact.title)
        )
        return list(self.db.scalars(stmt))

    def created_between(self, start: datetime, end: datetime) -> list[Artefact]:
        """Artefacts created in [start, end), oldest first."""
        stmt = (
            self._select()
            .where(Artefact.created_at >= start, Artefact.created_at < end)
            .order_by(Artefact.created_at, Artefact.title)
        )
        return list(self.db.scalars(stmt))

    def unattached(self) -> list[Artefact]:
        return list(self.db.scalars(self._select().where(Artefact.goal_id.is_(None))))

    def by_ids(self, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, Artefact]:
        if not ids:
            return {}
        return {a.id: a for a in self.db.scalars(self._select().where(Artefact.id.in_(ids)))}

    def file_counts(self, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, int]:
        """Ready files per artefact (pending uploads don't count)."""
        if not ids:
            return {}
        rows = self.db.execute(
            select(ArtefactFile.artefact_id, func.count())
            .where(
                ArtefactFile.user_id == self.user_id,
                ArtefactFile.artefact_id.in_(ids),
                ArtefactFile.status == ArtefactFileStatus.READY,
            )
            .group_by(ArtefactFile.artefact_id)
        )
        return {artefact_id: count for artefact_id, count in rows}

    def count_for_goal(self, goal_id: uuid.UUID) -> int:
        stmt = select(func.count()).where(
            Artefact.user_id == self.user_id, Artefact.goal_id == goal_id
        )
        return self.db.scalar(stmt) or 0


class ArtefactRefRepo(UserScopedRepo[ArtefactRef]):
    model = ArtefactRef
    label = "Link"

    def replace_for(
        self, source: Artefact, links: Sequence[WikiLink], targets: Mapping[str, uuid.UUID]
    ) -> None:
        """Make the stored refs match `links`; a link to the source itself stays unresolved."""
        self.db.execute(
            delete(ArtefactRef).where(
                ArtefactRef.user_id == self.user_id, ArtefactRef.source_artefact_id == source.id
            )
        )
        for link in links:
            target = targets.get(link.key)
            self.db.add(
                ArtefactRef(
                    user_id=self.user_id,
                    source_artefact_id=source.id,
                    target_artefact_id=None if target == source.id else target,
                    target_title=link.title,
                    target_key=link.key,
                )
            )
        self.db.flush()

    def resolve_pending(self, artefact: Artefact) -> int:
        """Point other artefacts' unresolved [[links]] with this title at it."""
        result = self.db.execute(
            update(ArtefactRef)
            .where(
                ArtefactRef.user_id == self.user_id,
                ArtefactRef.target_key == artefact.title.lower(),
                ArtefactRef.target_artefact_id.is_(None),
                ArtefactRef.source_artefact_id != artefact.id,
            )
            .values(target_artefact_id=artefact.id)
            .execution_options(synchronize_session=False)
        )
        return int(getattr(result, "rowcount", 0) or 0)

    def outgoing(self, source_id: uuid.UUID) -> list[ArtefactRef]:
        stmt = (
            self._select()
            .where(ArtefactRef.source_artefact_id == source_id)
            .order_by(ArtefactRef.created_at, ArtefactRef.target_key)
        )
        return list(self.db.scalars(stmt))

    def backlinks(self, target_id: uuid.UUID) -> list[Artefact]:
        stmt = (
            select(Artefact)
            .join(ArtefactRef, ArtefactRef.source_artefact_id == Artefact.id)
            .where(
                Artefact.user_id == self.user_id,
                ArtefactRef.user_id == self.user_id,
                ArtefactRef.target_artefact_id == target_id,
            )
            .order_by(func.lower(Artefact.title))
        )
        return list(self.db.scalars(stmt))

    def resolved_pairs(self) -> list[tuple[uuid.UUID, uuid.UUID]]:
        """(source, target) of every resolved link, for the graph."""
        rows = self.db.execute(
            select(ArtefactRef.source_artefact_id, ArtefactRef.target_artefact_id).where(
                ArtefactRef.user_id == self.user_id, ArtefactRef.target_artefact_id.is_not(None)
            )
        )
        return [(s, t) for s, t in rows if t is not None]


class ArtefactFileRepo(UserScopedRepo[ArtefactFile]):
    model = ArtefactFile
    label = "File"

    def get_for_artefact(self, artefact_id: uuid.UUID, file_id: uuid.UUID) -> ArtefactFile:
        stmt = self._select().where(
            ArtefactFile.id == file_id, ArtefactFile.artefact_id == artefact_id
        )
        f = self.db.scalar(stmt)
        if f is None:
            raise NotFoundError("File not found")
        return f

    def count_for(self, artefact_id: uuid.UUID) -> int:
        stmt = select(func.count()).where(
            ArtefactFile.user_id == self.user_id, ArtefactFile.artefact_id == artefact_id
        )
        return self.db.scalar(stmt) or 0
