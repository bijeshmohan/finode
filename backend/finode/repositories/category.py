"""Persistence for categories, always filtered by the user's id.

A category is an account one level under the Expenses or Income root (the owner's rule, 2026-12-19,
docs/developer/reference/budget.md): `Expenses:Groceries`, `Income:Salary`. Its kind is the root it sits
under. A line not yet categorised stays on the root itself; the rest of finode reads the root as the category
"Uncategorised" of its kind (`system_key` `uncategorised.expense` / `uncategorised.income`), which cannot be renamed,
closed, merged or deleted."""

import builtins
from dataclasses import dataclass
from datetime import date
from uuid import UUID, uuid4

from sqlmodel import Session, select

from ..category_icons import UNCATEGORISED as UNCATEGORISED_ICON
from ..models.account import Account
from ..models.category import ROOT_KINDS
from .account import AccountRepository

UNCATEGORISED = "Uncategorised"

__all__ = ["ROOT_KINDS", "UNCATEGORISED", "Category", "CategoryRepository"]


@dataclass(frozen=True)
class Category:
    """A category as the rest of finode reads it: its account and the kind its root gives it."""

    id: UUID
    name: str
    kind: str  # "expense" or "income"
    icon: str
    tint: str | None
    closed_on: date | None
    # Set only on a root read as Uncategorised.
    system_key: str | None
    # The root it sits under (itself for Uncategorised).
    root_id: UUID


class CategoryRepository:
    def __init__(self, db: Session, uid: UUID):
        self.db = db
        self.uid = uid
        self.ar = AccountRepository(db, uid)

    def roots(self) -> dict[str, UUID]:
        """The Expenses and Income roots, by kind."""
        ids = self.ar.root_ids()
        return {kind: ids[root] for root, kind in ROOT_KINDS.items() if root in ids}

    def list(self) -> builtins.list[Category]:
        """Every category of the person (both roots read as Uncategorised first), from the account list, which is
        loaded once per session (see repositories/cache.py)."""
        accounts = self.ar.list()
        kinds = {a.id: ROOT_KINDS[a.name] for a in accounts if a.parent_id is None and a.name in ROOT_KINDS}
        out = [
            Category(
                id=root_id,
                name=UNCATEGORISED,
                kind=kind,
                icon=UNCATEGORISED_ICON,
                tint=None,
                closed_on=None,
                system_key=f"uncategorised.{kind}",
                root_id=root_id,
            )
            for root_id, kind in kinds.items()
        ]
        out.extend(
            Category(
                id=a.id,
                name=a.name,
                kind=kinds[a.parent_id],
                icon=a.icon or UNCATEGORISED_ICON,
                tint=a.tint,
                closed_on=a.closed_on,
                system_key=None,
                root_id=a.parent_id,
            )
            for a in accounts
            if a.parent_id is not None and a.parent_id in kinds
        )
        return out

    def ids(self) -> builtins.set[UUID]:
        """Every account a line can be categorised by being on: the categories and the two roots."""
        return {c.id for c in self.list()}

    def read(self, category_id: UUID) -> Category | None:
        return next((c for c in self.list() if c.id == category_id), None)

    def account(self, category_id: UUID) -> Account:
        """The account row of a category the person has (not a root), to change."""
        found = self.ar.read(category_id)
        if found is None:
            raise ValueError(f"category '{category_id}' not found!")
        return found

    def used_by_lines(self, category_id: UUID) -> bool:
        from ..models.transaction import Posting

        return (
            self.db.exec(
                select(Posting.id).where(Posting.user_id == self.uid, Posting.account_id == category_id).limit(1)
            ).first()
            is not None
        )

    def add(self, name: str, kind: str, icon: str, tint: str | None, category_id: UUID | None = None) -> Account:
        """A new category: an account under its kind's root. `category_id` is the id a phone already gave it."""
        root = self.roots().get(kind)
        if root is None:
            raise ValueError(f"no root for {kind} categories!")
        account = Account(
            id=category_id or uuid4(),
            user_id=self.uid,
            book_id=self.ar.book_id(),
            name=name,
            parent_id=root,
            icon=icon,
            tint=tint,
        )
        self.db.add(account)
        self.db.flush()
        return account

    def save(self, account: Account) -> Account:
        self.db.add(account)
        self.db.flush()
        return account

    def delete(self, category_id: UUID) -> None:
        self.db.delete(self.account(category_id))
        self.db.flush()

    def set_closed(self, category_ids: builtins.list[UUID], day: date | None) -> None:
        self.ar.set_closed(category_ids, day)

    def present(self, account_id: UUID) -> tuple[UUID, UUID | None]:
        """A line's account as the API still shows it (until the apps read categories as accounts): a line on a
        category is on its root with the category named, a line on a root names the root (Uncategorised), any other
        line names no category."""
        found = self.read(account_id)
        return (found.root_id, found.id) if found is not None else (account_id, None)
