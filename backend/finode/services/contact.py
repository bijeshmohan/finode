"""Contacts: the people the owner lends to, borrows from and shares expenses with.

A contact is not an account. Its ledger side is two accounts made through the account service, named after the contact:
Assets › Contacts › X (X owes you) and Liabilities › Contacts › X (you owe X), both inside the budget. What X owes in all is read
from those accounts, never stored. A contact with entries is archived rather than deleted, and only once nothing is
owed either way. The account service refuses to rename, close, delete or merge the two accounts by themselves: they
follow the contact."""

import builtins
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from ..config import settings
from ..limits import ensure_room
from ..models.contact import Contact, PartyTransaction
from ..models.utils import utc_now
from ..repositories.contact import ContactRepository
from ..repositories.contact_link import LinkRepository
from ..repositories.obligation import ObligationRepository
from ..repositories.shared_expense import SharedExpenseRepository
from ..schemas.contact import ContactCreate, ContactDeleteResult, ContactRead, ContactUpdate
from .account import AccountService
from .contact_errors import (
    ContactArchivedError,
    ContactInUseError,
    ContactNotFoundError,
    InvalidContactAccountError,
)

RECEIVABLE, PAYABLE = "receivable", "payable"
# What a contact's two accounts were called before 2026-12-05, before the contact's name ("Due from Anu"); they are now
# named after the contact alone, under Assets › Contacts and Liabilities › Contacts. A file from before may still say so.
DUE_FROM, DUE_TO = "Due from", "Due to"


def person_name(account_name: str) -> str:
    """The contact's name in one of their accounts' names (Anu, or "Due from Anu" in an older file)."""
    for label in (DUE_FROM, DUE_TO):
        if account_name.startswith(f"{label} "):
            return account_name[len(label) + 1 :]
    return account_name


LAST_DAY = date(2999, 12, 31)


class ContactService:
    def __init__(self, accounts: AccountService, cr: ContactRepository | None = None):
        self.accounts = accounts
        self.ar = accounts.ar
        self.cr = cr or ContactRepository(self.ar.db, self.ar.uid)
        self.db = self.ar.db
        self.ob = ObligationRepository(self.db, self.ar.uid)
        self.expenses = SharedExpenseRepository(self.db, self.ar.uid)

    # ---- reading -----------------------------------------------------------------------------------

    def _account_ids(self, contact_id: UUID) -> dict[str, UUID]:
        return {link.role: link.account_id for link in self.cr.links() if link.contact_id == contact_id}

    def _read(
        self, contact: Contact, balances: dict[UUID, Decimal] | None = None, last: dict[UUID, date] | None = None
    ) -> ContactRead:
        ids = self._account_ids(contact.id)
        if balances is None:
            balances = {i: self._balance(i) for i in ids.values()}
        if last is None:
            last = self.ob.last_activity()
        receivable, payable = balances[ids[RECEIVABLE]], balances[ids[PAYABLE]]
        return ContactRead(
            id=contact.id,
            name=contact.name,
            email=contact.email,
            phone=contact.phone,
            notes=contact.notes,
            archived=contact.archived_at is not None,
            archived_at=contact.archived_at,
            receivable_account_id=ids[RECEIVABLE],
            payable_account_id=ids[PAYABLE],
            receivable=receivable,
            payable=payable,
            net=receivable - payable,
            last_activity=last.get(contact.id),
        )

    def account_ids(self, contact_id: UUID) -> dict[str, UUID]:
        """The ids of a contact's accounts by role ("receivable", "payable")."""
        return self._account_ids(self.get(contact_id).id)

    def get(self, contact_id: UUID) -> Contact:
        return self._get(contact_id)

    def _get(self, contact_id: UUID) -> Contact:
        contact = self.cr.read(contact_id)
        if contact is None:
            raise ContactNotFoundError
        return contact

    def list(
        self,
        include_archived: bool = False,
        q: str | None = None,
        owing: Literal["receivable", "payable"] | None = None,
        sort: Literal["name", "balance"] = "name",
    ) -> builtins.list[ContactRead]:
        """The contacts, by name or by how much is outstanding (the biggest first); archived ones only when asked.
        `q` looks in the name, email, phone and notes; `owing` keeps those who owe you (`receivable`) or whom you owe
        (`payable`)."""
        contacts = [c for c in self.cr.list() if include_archived or c.archived_at is None]
        if q and q.strip():
            wanted = q.strip().casefold()
            contacts = [
                c
                for c in contacts
                if any(wanted in (field or "").casefold() for field in (c.name, c.email, c.phone, c.notes))
            ]
        balances = {a.id: a.balance for a in self.accounts.list(as_of=LAST_DAY)}
        last = self.ob.last_activity()
        reads = [self._read(c, balances, last) for c in contacts]
        if owing == "receivable":
            reads = [r for r in reads if r.receivable > 0]
        elif owing == "payable":
            reads = [r for r in reads if r.payable > 0]
        if sort == "balance":
            return sorted(reads, key=lambda r: (-abs(r.net), r.name.casefold()))
        return sorted(reads, key=lambda r: r.name.casefold())

    def read(self, contact_id: UUID) -> ContactRead | None:
        contact = self.cr.read(contact_id)
        return None if contact is None else self._read(contact)

    def has_people(self) -> bool:
        """Whether anyone is kept as a contact (the accounts that stand for contacts are loaded once per request)."""
        return bool(self.ar.contact_account_ids())

    def people(self) -> builtins.list[Contact]:
        """The contacts as they are kept, archived ones too, without what each owes (`list` works that out)."""
        return self.cr.list()

    def made_of(self, transaction_id: UUID) -> builtins.list[PartyTransaction]:
        """What people made of an entry (a loan, a shared bill, a settlement…), one row per person. A gift only names the
        person, so it is left out: that entry is an ordinary one."""
        return [r for r in self.ob.party_rows(transaction_id=transaction_id) if r.purpose != "gift"]

    def person_by_account(self) -> dict[UUID, UUID]:
        """The contact behind each "Due from" and "Due to" account."""
        return {link.account_id: link.contact_id for link in self.cr.links()}

    def active(self, contact_id: UUID) -> Contact:
        """The contact for a new operation: it must exist and not be archived."""
        contact = self._get(contact_id)
        if contact.archived_at is not None:
            raise ContactArchivedError(f"'{contact.name}' is archived: restore the contact first!")
        return contact

    def owed(self, contact_id: UUID) -> dict[str, object]:
        """What the books say: `receivable` (they owe you) and `payable` (you owe them), counting entries dated ahead."""
        ids = self._account_ids(self._get(contact_id).id)
        return {role: self._balance(account_id) for role, account_id in ids.items()}

    def _balance(self, account_id: UUID):
        account = self.accounts.read(account_id, LAST_DAY)
        if account is None:
            raise ValueError("account not found!")
        return account.balance

    def own_account(self, account_id: UUID) -> UUID:
        """An account of the owner's where money can be kept or paid from: an asset or liability, not a contact's."""
        every = {a.id: a for a in self.accounts.ar.list()}
        account = every.get(account_id)
        if account is None:
            raise InvalidContactAccountError(f"account '{account_id}' not found!")
        if account.id in self.accounts.ar.contact_account_ids():
            raise InvalidContactAccountError(f"'{account.name}' belongs to a contact: name one of your own accounts!")
        if AccountService.root_name(account, every) not in ("Assets", "Liabilities"):
            raise InvalidContactAccountError(f"'{account.name}' is not an asset or liability account of yours!")
        return account.id

    # ---- writing -----------------------------------------------------------------------------------

    def _check_name_free(self, name: str, exclude: UUID | None = None) -> None:
        wanted = name.casefold()
        for other in self.cr.list():
            if other.id != exclude and other.name.casefold() == wanted:
                raise ValueError(f"you already have a contact called '{other.name}'!")

    def _root(self, name: str) -> UUID:
        roots = self.accounts.ensure_roots()
        return next(a.id for a in roots if a.parent_id is None and a.name == name)

    def create(self, data: ContactCreate) -> ContactRead:
        ensure_room(len(self.cr.list()), settings.max_contacts, "contacts")
        self._check_name_free(data.name)
        try:
            contact = self.cr.add(
                Contact(user_id=self.ar.uid, name=data.name, email=data.email, phone=data.phone, notes=data.notes)
            )
            for role, root in ((RECEIVABLE, "Assets"), (PAYABLE, "Liabilities")):
                account = self.accounts.create_contact_account(data.name, root, commit=False)
                self.cr.link(contact.id, account.id, role)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return self._read(contact)

    def update(self, contact_id: UUID, data: ContactUpdate) -> ContactRead:
        contact = self._get(contact_id)
        values = data.model_dump(exclude_unset=True)
        try:
            if "name" in values and values["name"] != contact.name:
                self._check_name_free(values["name"], exclude=contact.id)
                for role in (RECEIVABLE, PAYABLE):
                    self.accounts.rename_contact_account(self._account_ids(contact.id)[role], values["name"])
            for key, value in values.items():
                setattr(contact, key, value)
            self.cr.save(contact)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return self._read(contact)

    def _settled(self, contact: Contact) -> None:
        for role, balance in self.owed(contact.id).items():
            if balance != 0:
                raise ContactInUseError(
                    f"{contact.name} "
                    + ("owes you" if role == RECEIVABLE else "is owed by you")
                    + f" {balance:f}: settle up first!"
                )

    def archive(self, contact_id: UUID) -> ContactRead:
        """Hide the contact from new operations; its history stays. Refused while anything is owed either way."""
        contact = self._get(contact_id)
        if contact.archived_at is None:
            self._settled(contact)
            contact.archived_at = utc_now()
            self.cr.save(contact)
            self.db.commit()
        return self._read(contact)

    def restore(self, contact_id: UUID) -> ContactRead:
        contact = self._get(contact_id)
        if contact.archived_at is not None:
            contact.archived_at = None
            self.cr.save(contact)
            self.db.commit()
        return self._read(contact)

    def delete(self, contact_id: UUID) -> ContactDeleteResult:
        """Remove a contact no money ever moved with, for good. One with entries is archived instead (and only when
        nothing is owed), and the answer says which happened."""
        contact = self._get(contact_id)
        read = self._read(contact)
        ids = list(self._account_ids(contact.id).values())
        if (
            self.ob.party_rows(contact_id=contact.id)
            or self.expenses.uses_contact(contact.id)
            or any(self.accounts.tr.postings_for_account(account_id) for account_id in ids)
        ):
            return ContactDeleteResult(outcome="archived", contact=self.archive(contact_id))
        try:
            LinkRepository(self.db, self.ar.uid).forget_contact(contact.id)
            self.cr.delete(contact)
            for account_id in ids:
                self.accounts.delete_contact_account(account_id)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return ContactDeleteResult(outcome="deleted", contact=read)
