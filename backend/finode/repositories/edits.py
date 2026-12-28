"""Remembers when the person last changed or deleted an entry: of two changes to one, the later stands."""

from datetime import UTC, datetime
from uuid import UUID

from sqlmodel import Session

from ..models.sync import Edit
from ..models.utils import utc_now


class EditRepository:
    def __init__(self, db: Session, uid: UUID):
        self.db = db
        self.uid = uid

    def note(self, transaction_id: UUID, *, deleted: bool = False, made: datetime | None = None) -> None:
        """The entry was changed or deleted, now or when it was `made` on a phone. Nothing is committed."""
        self.db.merge(Edit(transaction_id=transaction_id, user_id=self.uid, made=made or utc_now(), deleted=deleted))

    def last(self, transaction_id: UUID) -> tuple[datetime, bool] | None:
        """When that was, and whether it was deleted; none for an entry that is as it was recorded."""
        edit = self.db.get(Edit, transaction_id)
        if edit is None or edit.user_id != self.uid:
            return None
        made = edit.made if edit.made.tzinfo else edit.made.replace(tzinfo=UTC)  # SQLite hands it back without
        return made, edit.deleted
