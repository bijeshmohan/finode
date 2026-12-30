"""Erase a person's books, or everything of theirs.

Every table that has a `user_id` column holds somebody's data, so the erasure walks all of them (children before
parents) instead of a list that a new feature could forget. Clearing the books keeps what belongs to the person
rather than the books: their settings (the profile), their assistants' tokens and connections, and their two-step sign-in.
"""

from typing import cast
from uuid import UUID

from sqlalchemy import CursorResult, delete
from sqlmodel import Session, SQLModel

from ...repositories.sync import SyncRepository

# Kept when only the books are cleared.
KEPT_WITH_THE_BOOKS = {"profiles", "api_tokens", "oauth_grants", "locks"}
# The record of changes: deleting everything else writes to it, so it goes last (SyncRepository.start_again).
WRITTEN_BY_TRIGGERS = {"sync_changes", "sync_states"}


class EraseService:
    def __init__(self, db: Session, uid: UUID):
        self.db = db
        self.uid = uid

    def _delete(self, keep: set[str]) -> dict[str, int]:
        removed: dict[str, int] = {}
        for table in reversed(SQLModel.metadata.sorted_tables):
            if "user_id" not in table.c or table.name in keep | WRITTEN_BY_TRIGGERS:
                continue
            result = self.db.execute(delete(table).where(table.c.user_id == self.uid))
            count = cast(CursorResult, result).rowcount  # a DELETE returns a CursorResult
            if count:
                removed[table.name] = count
        SyncRepository(self.db, self.uid).start_again(keep_profile="profiles" in keep)
        return removed

    def _erase(self, keep: set[str]) -> dict[str, int]:
        try:
            removed = self._delete(keep)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return removed

    def erase_books(self) -> dict[str, int]:
        """Accounts, transactions, budget and the audit trail."""
        removed = self._erase(KEPT_WITH_THE_BOOKS)
        return removed

    def make_room(self) -> None:
        """Clears the books for others to take their place in the same commit, which is the caller's."""
        self._delete(KEPT_WITH_THE_BOOKS)
        self.db.expire_all()

    def erase_everything(self) -> dict[str, int]:
        """Everything of the person's in the database, settings and assistant access included."""
        return self._erase(set())
