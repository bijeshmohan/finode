"""Persistence for contacts, always filtered by the user's id. The accounts that stand for them carry their id
(`accounts.contact_id`)."""

import builtins
from uuid import UUID

from sqlmodel import Session, select

from ..models.contact import Contact
from .cache import remembered


class ContactRepository:
    def __init__(self, db: Session, uid: UUID):
        self.db = db
        self.uid = uid

    def list(self) -> builtins.list[Contact]:
        """Every contact of the person (archived ones too), loaded once per session (see repositories/cache.py)."""
        statement = select(Contact).where(Contact.user_id == self.uid)
        return list(remembered(self.db, ("contacts", self.uid), lambda: self.db.exec(statement).all()))

    def read(self, contact_id: UUID) -> Contact | None:
        return next((c for c in self.list() if c.id == contact_id), None)

    def add(self, contact: Contact) -> Contact:
        self.db.add(contact)
        self.db.flush()
        return contact

    def save(self, contact: Contact) -> Contact:
        self.db.add(contact)
        self.db.flush()
        return contact

    def delete(self, contact: Contact) -> None:
        """Remove the contact (its accounts are the caller's to remove first)."""
        self.db.delete(contact)
        self.db.flush()
