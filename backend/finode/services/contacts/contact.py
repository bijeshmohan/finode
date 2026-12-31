"""Contacts: the people the owner lends to, borrows from and shares expenses with.

A contact is not an account. Its ledger side is made through the account service: an account of each type, named after the
contact, under that type's Contacts. Inside the budget Assets › Cash › Contacts › X (X owes you) and Liabilities › Credit ›
Contacts › X (you owe X), the short-term side of splits and small loans; outside it, for a large loan, Assets › Reserve ›
Contacts › X and Liabilities › Loan › Contacts › X. What X owes in all is read from those accounts, never stored. A contact
with entries is archived rather than deleted, and only once nothing is owed either way. The account service refuses to
rename, close, delete or merge the accounts by themselves: they follow the contact."""

import builtins
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4

from ...config import settings
from ...formatting import grouping_for, money, with_currency
from ...limits import ensure_room
from ...models.contact import Contact, Dealing
from ...models.utils import utc_now
from ...repositories.contact import ContactRepository
from ...repositories.obligation import ObligationRepository
from ...repositories.shared_expense import SharedExpenseRepository
from ...schemas.contact import ContactDeleteResult, ContactNew, ContactRead, ContactUpdate
from ..ledger.account import AccountService
from ..ledger.account_types import outside_type
from .contact_errors import (
    ContactArchivedError,
    ContactInUseError,
    ContactNotFoundError,
    InvalidContactAccountError,
)

RECEIVABLE, PAYABLE = "receivable", "payable"
# The same two, outside the budget.
RECEIVABLE_OUTSIDE, PAYABLE_OUTSIDE = "receivable_outside", "payable_outside"
# What a contact's account of each type stands for.
ROLE_OF_TYPE: dict[str, str] = {
    "assets.cash": RECEIVABLE,
    "liabilities.cards": PAYABLE,
    "assets.investment": RECEIVABLE_OUTSIDE,
    "liabilities.loan": PAYABLE_OUTSIDE,
}


def role(owed: str, outside: bool) -> str:
    """The role of the account that holds what is owed (`receivable` or `payable`) inside or outside the budget."""
    return f"{owed}_outside" if outside else owed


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
        return {ROLE_OF_TYPE[a.type]: a.id for a in self.ar.list() if a.contact_id == contact_id and a.type}

    def _read(
        self, contact: Contact, balances: dict[UUID, Decimal] | None = None, last: dict[UUID, date] | None = None
    ) -> ContactRead:
        ids = self._account_ids(contact.id)
        if balances is None:
            balances = self.accounts.balances(list(ids.values()), LAST_DAY)
        if last is None:
            last = self.ob.last_activity()
        receivable, payable = balances[ids[RECEIVABLE]], balances[ids[PAYABLE]]
        receivable_outside, payable_outside = balances[ids[RECEIVABLE_OUTSIDE]], balances[ids[PAYABLE_OUTSIDE]]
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
            receivable_outside_account_id=ids[RECEIVABLE_OUTSIDE],
            payable_outside_account_id=ids[PAYABLE_OUTSIDE],
            receivable=receivable,
            payable=payable,
            receivable_outside=receivable_outside,
            payable_outside=payable_outside,
            net=receivable + receivable_outside - payable - payable_outside,
            last_activity=last.get(contact.id),
        )

    def account_ids(self, contact_id: UUID) -> dict[str, UUID]:
        """The ids of a contact's accounts by role ("receivable", "payable", "receivable_outside"…; see `role`)."""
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
            reads = [r for r in reads if r.receivable > 0 or r.receivable_outside > 0]
        elif owing == "payable":
            reads = [r for r in reads if r.payable > 0 or r.payable_outside > 0]
        if sort == "balance":
            return sorted(reads, key=lambda r: (-abs(r.net), r.name.casefold()))
        return sorted(reads, key=lambda r: r.name.casefold())

    def read(self, contact_id: UUID) -> ContactRead | None:
        contact = self.cr.read(contact_id)
        return None if contact is None else self._read(contact)

    def has_any(self) -> bool:
        """Whether anyone is kept as a contact (the accounts that stand for contacts are loaded once per request)."""
        return bool(self.ar.contact_account_ids())

    def everyone(self) -> builtins.list[Contact]:
        """The contacts as they are kept, archived ones too, without what each owes (`list` works that out)."""
        return self.cr.list()

    def made_of(self, transaction_id: UUID) -> builtins.list[Dealing]:
        """What contacts made of an entry (a loan, a shared bill, a settlement…), one row per person. A gift only names the
        contact, so it is left out: that entry is an ordinary one."""
        return [r for r in self.ob.party_rows(transaction_id=transaction_id) if r.purpose != "gift"]

    def contact_by_account(self) -> dict[UUID, UUID]:
        """The contact behind each of the accounts that stand for contacts."""
        return {a.id: a.contact_id for a in self.ar.list() if a.contact_id is not None}

    def outside_accounts(self) -> frozenset[UUID]:
        """The contacts' accounts outside the budget."""
        return frozenset(a.id for a in self.ar.list() if a.contact_id is not None and outside_type(a))

    def active(self, contact_id: UUID) -> Contact:
        """The contact for a new operation: it must exist and not be archived."""
        contact = self._get(contact_id)
        if contact.archived_at is not None:
            raise ContactArchivedError(f"'{contact.name}' is archived: restore the contact first!")
        return contact

    def owed(self, contact_id: UUID) -> dict[str, Decimal]:
        """What the books say: `receivable` (they owe you) and `payable` (you owe them), and the same outside the budget
        (`receivable_outside`, `payable_outside`), counting entries dated ahead."""
        ids = self._account_ids(self._get(contact_id).id)
        found = self.accounts.balances(list(ids.values()), LAST_DAY)
        return {r: found[account_id] for r, account_id in ids.items()}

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

    def has(self, contact_id: UUID) -> bool:
        return self.cr.read(contact_id) is not None

    def same(self, name: str) -> UUID | None:
        """The contact of the same name (capitals aside), if there is one and they are not archived."""
        wanted = name.casefold()
        return next((c.id for c in self.cr.list() if c.archived_at is None and c.name.casefold() == wanted), None)

    def create(self, data: ContactNew, contact_id: UUID | None = None) -> ContactRead:
        """`contact_id` is the id a phone already gave them."""
        ensure_room(len(self.cr.list()), settings.max_contacts, "contacts")
        self._check_name_free(data.name)
        try:
            contact = self.cr.add(
                Contact(
                    id=contact_id or uuid4(),
                    user_id=self.ar.uid,
                    name=data.name,
                    email=data.email,
                    phone=data.phone,
                    notes=data.notes,
                )
            )
            self.accounts.create_contact_accounts(contact.id, contact.name)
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
                for account_id in self._account_ids(contact.id).values():
                    self.accounts.rename_contact_account(account_id, values["name"])
            for key, value in values.items():
                setattr(contact, key, value)
            self.cr.save(contact)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return self._read(contact)

    def _settled(self, contact: Contact) -> None:
        for owed, balance in self.owed(contact.id).items():
            if balance != 0:
                code = self.accounts.currency().code
                raise ContactInUseError(
                    (
                        f"{contact.name} still owes you "
                        if owed.startswith(RECEIVABLE)
                        else f"You still owe {contact.name} "
                    )
                    + with_currency(money(balance, grouping_for(code)), code)
                    + (" outside the budget" if owed.endswith("_outside") else "")
                    + ": settle up first!"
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
            for account_id in ids:  # before the contact they name
                self.accounts.delete_contact_account(account_id)
            self.cr.delete(contact)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return ContactDeleteResult(outcome="deleted", contact=read)
