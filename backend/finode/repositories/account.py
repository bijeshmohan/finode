"""Persistence for accounts, always filtered by the user's id."""

import builtins
from datetime import date
from uuid import UUID

from sqlmodel import Session, col, func, select

from ..models.account import Account
from ..schemas.account import AccountBase, AccountUpdate
from .book import BookRepository
from .cache import remember, remembered


class AccountRepository:
    def __init__(self, db: Session, uid: UUID, origin: str | None = None):
        self.db = db
        self.uid = uid
        # Who is making the changes ("web", "api", "mcp:<token name>"): the origin a merge writes on the entries it moves.
        self.origin = origin

    def create(
        self,
        data: AccountBase,
        pinned: bool = False,
        contact_id: UUID | None = None,
    ) -> Account:
        values = data.model_dump()
        account = Account(
            **values,
            pinned=pinned,
            contact_id=contact_id,
            user_id=self.uid,
            book_id=self.book_id(),
        )
        self.db.add(account)
        self.db.flush()
        return account

    def book_id(self) -> UUID:
        """The book new accounts go in."""
        return BookRepository(self.db, self.uid).current_id()

    def count(self) -> int:
        return self.db.exec(select(func.count()).select_from(Account).where(Account.user_id == self.uid)).one()

    def read(self, account_id: UUID) -> Account | None:
        statement = select(Account).where(
            Account.id == account_id,
            Account.user_id == self.uid,
        )
        account = self.db.exec(statement).first()
        return account

    def list(self) -> builtins.list[Account]:
        """Every account of the person, loaded once per session (see repositories/cache.py)."""
        statement = select(Account).where(Account.user_id == self.uid)

        def load() -> builtins.list[Account]:
            rows = self.db.exec(statement).all()
            if rows:  # the book they are all in comes along (BookRepository.current_id)
                remember(self.db, ("book", self.uid), rows[0].book_id)
            return list(rows)

        return list(remembered(self.db, ("accounts", self.uid), load))

    def root_ids(self) -> dict[str, UUID]:
        """The id of each root (Assets, Liabilities, Equity, Income, Expenses) by its name."""
        return {a.name: a.id for a in self.list() if a.parent_id is None}

    def read_by_name(
        self,
        name: str,
        parent_id: UUID | None = None,
    ) -> Account | None:
        statement = select(Account).where(
            Account.name == name,
            Account.user_id == self.uid,
            Account.parent_id == parent_id,
        )
        account = self.db.exec(statement).first()
        return account

    def update(self, account_id: UUID, data: AccountUpdate) -> Account | None:
        account = self.read(account_id)
        if not account:
            return None
        values = data.model_dump(exclude_unset=True, exclude={"balance"})
        for key, value in values.items():
            setattr(account, key, value)
        self.db.add(account)
        self.db.flush()
        return account

    def place(self, account_id: UUID, parent_id: UUID, name: str, type: str | None) -> None:
        """Put an account under a root with a name and a type (converting older books: no rules are checked here).
        Nothing is committed."""
        account = self.read(account_id)
        if account is not None:
            account.parent_id, account.name, account.type = parent_id, name, type
            self.db.add(account)
            self.db.flush()

    def delete(self, account_id: UUID) -> Account | None:
        account = self.read(account_id)
        if not account:
            return None
        self.db.delete(account)
        self.db.flush()
        return account

    def set_closed(self, account_ids: builtins.list[UUID], day: date | None) -> None:
        for account in self.db.exec(
            select(Account).where(Account.user_id == self.uid, col(Account.id).in_(account_ids))
        ).all():
            account.closed_on = day
            self.db.add(account)
            self.db.flush()
        self.db.flush()

    def has_children(self, account_id: UUID) -> bool:
        statement = select(Account).where(
            Account.parent_id == account_id,
            Account.user_id == self.uid,
        )
        return self.db.exec(statement).first() is not None

    def contact_account_ids(self) -> frozenset[UUID]:
        """The accounts that stand for contacts (Assets:Cash:Contacts:X and the same under the other types), from the
        account list."""
        return frozenset(a.id for a in self.list() if a.contact_id is not None)
