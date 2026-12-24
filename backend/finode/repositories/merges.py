"""Remembers where an account, a category or an envelope went when it was merged into another."""

from collections.abc import Iterable
from uuid import UUID

from sqlmodel import Session, col, select, update

from ..models.sync import Merge


class MergeRepository:
    def __init__(self, db: Session, uid: UUID):
        self.db = db
        self.uid = uid

    def record(self, source: UUID, target: UUID) -> None:
        """`source` is part of `target` from now on, and so is whatever went into `source` before. Nothing is
        committed."""
        self.db.exec(
            update(Merge).where(col(Merge.user_id) == self.uid, col(Merge.into_id) == source).values(into_id=target)
        )
        self.db.add(Merge(id=source, user_id=self.uid, into_id=target))

    def where(self, ids: Iterable[UUID]) -> dict[UUID, UUID]:
        """Where those of `ids` that were merged away are now."""
        found = self.db.exec(select(Merge).where(col(Merge.user_id) == self.uid, col(Merge.id).in_(set(ids)))).all()
        return {merge.id: merge.into_id for merge in found}
