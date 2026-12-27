"""Bills the owner paid and shares with contacts.

A bill (who shares it and how) is saved and recorded as one ordinary ledger entry:

- the owner's own share is spent (a debit to Expenses, on its categories), so only that counts against their budget;
- the whole bill leaves the accounts it was paid from (credits, one per account);
- each contact owes the owner their share (debit Assets:Cash:Contacts:X), as an obligation of that one contact.

**The owner always paid** (their choice, 2026-12-22): what a friend paid is the friend's to record, and paying them back
is an ordinary expense. So who paid is not kept apart: the accounts and the categories are the entry's own lines. A bill
recorded before that may have been paid by a friend in part; what is owed on it says so (`_paid_by_others`), and it is
read and reversed like any other but not edited.

Drafts (saved, not yet recorded) were only reachable through the old `/api/shared-expenses` routes, removed 2026-12-19;
an older one may still be in the books, and `cancel` removes it."""

import builtins
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from ...models.contact import Share, Split
from ...models.transaction import PostingSide
from ...repositories.obligation import ObligationRepository
from ...repositories.shared_expense import SharedExpenseRepository
from ...schemas.day import Day
from ...schemas.envelope import EnvelopePart
from ...schemas.shared_expense import (
    ExpensePreview,
    OwedRead,
    SharedContactRead,
    SharedExpenseCreate,
    SharedExpenseRead,
    SharedWithRead,
    ShareRead,
    SpentIn,
    SplitMethod,
)
from ...schemas.transaction import PostingCreate, TransactionCreate, TransactionUpdate
from ..ledger.splits import InvalidExpenseAllocationError, split
from ..ledger.transaction import TransactionService, decimal_places
from .contact import RECEIVABLE, ContactService
from .contact_errors import (
    DuplicateRequestError,
    InvalidExpenseContributionError,
    ReversalBlockedError,
    SharedExpenseNotFoundError,
)
from .netting import NettingService
from .obligation import outstanding

ZERO = Decimal("0.00")


@dataclass
class _Contact:
    contact_id: UUID | None  # none for the owner
    name: str
    share: Decimal
    value: Decimal | None


@dataclass
class _Plan:
    description: str
    total: Decimal
    date: Day
    method: SplitMethod
    contacts: list[_Contact]


class ExpenseSharingService:
    def __init__(
        self,
        contacts: ContactService,
        transactions: TransactionService,
        ob: ObligationRepository,
        er: SharedExpenseRepository,
    ):
        self.contacts = contacts
        self.transactions = transactions  # made with contacts=True
        self.ob = ob
        self.er = er
        self.db = er.db
        self.netting = NettingService.within(contacts, transactions, ob)

    # ---- working out a plan ------------------------------------------------------------------------

    @staticmethod
    def _owner(plan: _Plan) -> _Contact:
        return next(p for p in plan.contacts if p.contact_id is None)

    def _plan(self, data: SharedExpenseCreate) -> _Plan:
        """Check who shares the bill and work the shares out. Raises what is wrong; the accounts it was paid from are
        checked by `_lines`, so a preview needs none."""
        places = self.transactions.currency().decimals
        if decimal_places(data.total_amount) > places:
            raise InvalidExpenseAllocationError(f"amounts can have at most {places} decimal places!")
        owners = [p for p in data.participants if p.is_self]
        if len(owners) != 1:
            raise InvalidExpenseAllocationError("you (is_self) must be one of the participants, once!")
        ids = [p.contact_id for p in data.participants if p.contact_id is not None]
        if len(set(ids)) != len(ids):
            raise InvalidExpenseAllocationError("a contact is listed twice!")
        for contact_id in ids:
            self.contacts.active(contact_id)
        names = {c.id: c.name for c in self.contacts.cr.list()}
        values = [p.value for p in data.participants]
        shares = split(data.total_amount, data.split_method, values, places)
        contacts = [
            _Contact(
                contact_id=p.contact_id,
                name="You" if p.contact_id is None else names[p.contact_id],
                share=share,
                value=p.value if data.split_method != "equal" else None,
            )
            for p, share in zip(data.participants, shares, strict=True)
        ]
        return _Plan(data.description, data.total_amount, data.date, data.split_method, contacts)

    def _paid_lines(self, data: SharedExpenseCreate) -> builtins.list[PostingCreate]:
        """What left each of the owner's accounts: together, the whole bill."""
        places = self.transactions.currency().decimals
        accounts: set[UUID] = set()
        lines = []
        for payment in data.payments:
            account_id = self.contacts.own_account(payment.account_id)
            if account_id in accounts:
                raise InvalidExpenseContributionError("an account is listed twice among your payments!")
            if decimal_places(payment.amount) > places:
                raise InvalidExpenseContributionError(f"amounts can have at most {places} decimal places!")
            accounts.add(account_id)
            lines.append(
                PostingCreate(
                    account_id=account_id,
                    side=PostingSide.CREDIT,
                    amount=payment.amount,
                    posted_on=payment.posted_on,
                )
            )
        paid = sum((line.amount for line in lines), ZERO)
        if paid != data.total_amount:
            raise InvalidExpenseContributionError(
                f"the accounts add up to {paid:f}, not the bill's {data.total_amount:f}: say what each one paid!"
            )
        return lines

    def _check_spent(self, spent: builtins.list[SpentIn]) -> None:
        known = {c.id: c for c in self.transactions.cr.list()}
        for part in spent:
            if part.category_id is None:
                continue
            found = known.get(part.category_id)
            if found is None or found.kind != "expense":
                raise InvalidExpenseAllocationError("the category must be one of your expense categories!")
            if found.closed_on is not None:
                raise InvalidExpenseAllocationError(f"category '{found.name}' is closed: reopen it to use it!")

    def _spent_lines(self, share: Decimal, spent: builtins.list[SpentIn]) -> builtins.list[PostingCreate]:
        """The owner's share on the categories of `spent`, in the proportions given there: a category's part follows
        when the share changes. With none it waits on Expenses to be categorised."""
        if share == 0:
            return []
        root = self.contacts.accounts.ar.root_ids()["Expenses"]
        parts = spent or [SpentIn(category_id=None, amount=share)]
        amounts = split(share, "shares", [p.amount for p in parts], self.transactions.currency().decimals)
        return [
            PostingCreate(account_id=root, side=PostingSide.DEBIT, amount=amount, category_id=part.category_id)
            for part, amount in zip(parts, amounts, strict=True)
            if amount > 0
        ]

    def _spent_now(self, transaction_id: UUID) -> builtins.list[SpentIn]:
        """What an entry's expense is on today, so that sharing it, or changing how it is shared, keeps its
        categories."""
        root = self.contacts.accounts.ar.root_ids()["Expenses"]
        entry = self.transactions.read(transaction_id)
        return [
            SpentIn(category_id=p.category_id, amount=p.amount)
            for p in (entry.postings if entry else [])
            if p.side == PostingSide.DEBIT and p.account_id == root
        ]

    def _lines(
        self, plan: _Plan, data: SharedExpenseCreate, spent: builtins.list[SpentIn]
    ) -> builtins.list[PostingCreate]:
        """The ledger lines (see the module note); they balance because the shares and the accounts both add up to the
        bill."""
        lines = self._spent_lines(self._owner(plan).share, spent) + self._paid_lines(data)
        for contact in plan.contacts:
            if contact.contact_id is not None and contact.share > 0:
                account_id = self.contacts.account_ids(contact.contact_id)[RECEIVABLE]
                lines.append(PostingCreate(account_id=account_id, side=PostingSide.DEBIT, amount=contact.share))
        return lines

    def _describe(self, plan: _Plan, owed: builtins.list[OwedRead] | None = None) -> ExpensePreview:
        """The plan as it is read. `owed` is what a stored bill left owed; by default each contact owes their share."""
        if owed is None:
            owed = [
                OwedRead(contact_id=p.contact_id, name=p.name, direction="receivable", amount=p.share)
                for p in plan.contacts
                if p.contact_id is not None and p.share > 0
            ]
        return ExpensePreview(
            description=plan.description,
            total_amount=plan.total,
            date=plan.date,
            split_method=plan.method,
            user_share=self._owner(plan).share,
            shares=[
                ShareRead(
                    is_self=p.contact_id is None,
                    contact_id=p.contact_id,
                    name=p.name,
                    share_amount=p.share,
                    share_value=p.value,
                )
                for p in plan.contacts
            ],
            owed=owed,
            others_owe=sum((o.amount for o in owed if o.direction == "receivable"), ZERO),
        )

    def preview(self, data: SharedExpenseCreate) -> ExpensePreview:
        """What the expense would do, saving nothing."""
        return self._describe(self._plan(data))

    # ---- storing the plan ---------------------------------------------------------------------------

    def _store(self, plan: _Plan) -> Split:
        expense = self.er.add(
            Split(
                user_id=self.er.uid,
                description=plan.description,
                date=plan.date,
                total_amount=plan.total,
                split_method=plan.method,
            )
        )
        for contact in plan.contacts:
            self.db.add(
                Share(
                    user_id=self.er.uid,
                    split_id=expense.id,
                    contact_id=contact.contact_id,
                    is_self=contact.contact_id is None,
                    share_amount=contact.share,
                    share_value=contact.value,
                )
            )
        self.db.flush()
        return expense

    def _get(self, expense_id: UUID, lock: bool = False) -> Split:
        expense = self.er.read(expense_id, lock=lock)
        if expense is None:
            raise SharedExpenseNotFoundError
        return expense

    @staticmethod
    def _paid_by_others(plan: _Plan, owed: builtins.list[OwedRead]) -> bool:
        """Whether a contact paid towards the bill (one recorded before 2026-12-22): they then owe less than their
        share, or are owed."""
        owes = {o.contact_id: o.amount for o in owed if o.direction == "receivable"}
        return any(p.share != owes.get(p.contact_id, ZERO) for p in plan.contacts if p.contact_id is not None)

    def _read(self, expense: Split) -> SharedExpenseRead:
        """A stored bill, with the shares as they were worked out then (not worked out again)."""
        names = {c.id: c.name for c in self.contacts.cr.list()}
        plan = _Plan(
            description=expense.description,
            total=expense.total_amount,
            date=expense.date,
            method=expense.split_method,  # pyrefly: ignore[bad-argument-type]  # a database CHECK limits it
            contacts=[
                _Contact(
                    contact_id=s.contact_id,
                    name="You" if s.contact_id is None else names[s.contact_id],
                    share=s.share_amount,
                    value=s.share_value,
                )
                for s in self.er.shares(expense.id)
            ],
        )
        entry_id = expense.transaction_id
        owed = [
            OwedRead(
                contact_id=o.contact_id,
                name=names[o.contact_id],
                direction=o.direction,  # pyrefly: ignore[bad-argument-type]  # a database CHECK limits it
                amount=o.original_amount,
            )
            for o in (self.ob.obligations(source_transaction_id=entry_id) if entry_id else [])
        ]
        return SharedExpenseRead(
            **self._describe(plan, owed).model_dump(),
            id=expense.id,
            status=expense.status,  # pyrefly: ignore[bad-argument-type]  # a database CHECK limits it
            transaction_id=entry_id,
            paid_by_others=entry_id is not None and self._paid_by_others(plan, owed),
        )

    def of_entry(self, transaction_id: UUID) -> SharedExpenseRead | None:
        """The shared expense a ledger entry was made by, if one was."""
        found = self.er.by_transaction(transaction_id)
        return self._read(found) if found is not None else None

    def shared_with(self, bill: SharedExpenseRead) -> SharedWithRead:
        """Who shares a recorded bill and what each still owes on it, with the day it was paid back."""
        obligations = {o.contact_id: o for o in self.ob.obligations(source_transaction_id=bill.transaction_id)}
        settled = self.ob.settled([o.id for o in obligations.values()])
        paid_back = self.ob.settled_days([o.id for o in obligations.values()])
        contacts = []
        for share in bill.shares:
            if share.contact_id is None:
                continue
            owed = obligations.get(share.contact_id)
            left = outstanding(owed, settled.get(owed.id, ZERO)) if owed else ZERO
            contacts.append(
                SharedContactRead(
                    contact_id=share.contact_id,
                    name=share.name,
                    share=share.share_amount,
                    direction="payable" if owed and owed.direction == "payable" else "receivable",
                    outstanding=left,
                    settled_on=paid_back.get(owed.id) if owed and left <= 0 else None,
                )
            )
        return SharedWithRead(
            your_share=bill.user_share,
            still_owed=sum((p.outstanding for p in contacts if p.direction == "receivable"), ZERO),
            contacts=contacts,
        )

    # ---- writing -----------------------------------------------------------------------------------

    def create(
        self,
        data: SharedExpenseCreate,
        key: str | None = None,
        comment: str | None = None,
        tags: builtins.list[str] | None = None,
        related_id: UUID | None = None,
        envelopes: builtins.list[EnvelopePart] | None = None,
        transaction_id: UUID | None = None,
    ) -> SharedExpenseRead:
        """Save a shared expense and record it: the ledger entry, what each contact owes or is owed, and their activity,
        all in one commit. `comment`, `tags`, `related_id` and `envelopes` (what pays for the owner's share) belong to
        the entry; `transaction_id` is the id a phone already gave it."""
        if key and (found := self.ob.request(key)) is not None:
            return self._replay(found.transaction_id, data)
        plan = self._plan(data)
        self._check_spent(data.spent)
        lines = self._lines(plan, data, data.spent)
        try:
            expense = self._store(plan)
            self._confirm(
                expense,
                plan,
                lines,
                key,
                comment,
                tags=tags,
                related_id=related_id,
                envelopes=envelopes,
                named=transaction_id,
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return self._read(expense)

    def _replay(self, transaction_id: UUID, data: SharedExpenseCreate) -> SharedExpenseRead:
        found = self.er.by_transaction(transaction_id)
        if found is None:
            raise DuplicateRequestError("this idempotency key was already used for a different request!")
        read = self._read(found)
        if (read.description, read.total_amount, read.date) != (data.description, data.total_amount, data.date):
            raise DuplicateRequestError("this idempotency key was already used for a different request!")
        return read

    def _confirm(
        self,
        expense: Split,
        plan: _Plan,
        lines: builtins.list[PostingCreate],
        key: str | None,
        comment: str | None = None,
        onto: UUID | None = None,
        tags: builtins.list[str] | None = None,
        related_id: UUID | None = None,
        envelopes: builtins.list[EnvelopePart] | None = None,
        named: UUID | None = None,
    ) -> None:
        """Record the ledger entry and everything about it (the caller commits). With `onto`, an entry that already exists
        becomes the bill, in place (it keeps its id; tags and related link are the ones given); `named` is the id a new
        one gets."""
        if onto is None:
            entry = self.transactions.create(
                TransactionCreate(
                    date=expense.date,
                    payee=expense.description,
                    comment=comment,
                    postings=lines,
                    tags=tags or [],
                    related_id=related_id,
                    envelopes=envelopes or [],
                ),
                commit=False,
                transaction_id=named,
            )
        else:
            changes = TransactionUpdate(
                date=expense.date,
                payee=expense.description,
                comment=comment,
                postings=lines,
                tags=tags or [],
                related_id=related_id,
            )
            if envelopes is None:
                envelopes = self.transactions.shrunk_split(onto, lines)
            if envelopes is not None:
                changes.envelopes = envelopes
            changed = self.transactions.update(onto, changes, commit=False)
            if changed is None:
                raise SharedExpenseNotFoundError
            entry = changed
        for contact in plan.contacts:
            if contact.contact_id is None:
                continue
            self.ob.add_party(contact.contact_id, entry.id, "expense", "sent")
            if contact.share > 0:
                self.ob.add_obligation(contact.contact_id, entry.id, "shared_expense", "receivable", contact.share)
        expense.transaction_id, expense.status = entry.id, "confirmed"
        self.db.add(expense)
        if key:
            self.ob.add_request(key, entry.id)
        self.db.flush()
        self.netting.even_out(p.contact_id for p in plan.contacts if p.contact_id is not None)

    def detach(self, transaction_id: UUID) -> bool:
        """Before a bill shared with contacts is edited into something else: its shares, activity rows and
        obligations go (the caller then saves the new lines and rolls everything back if that fails). False for an entry
        that is not one; refused once anything was settled against what it left owed."""
        expense = self.er.by_transaction(transaction_id)
        if expense is None:
            return False
        owed = self.ob.obligations(source_transaction_id=transaction_id, lock=True)
        self.netting.release([o.id for o in owed])
        if self.ob.any_settled(owed):
            raise ReversalBlockedError("something was paid back against this: reverse that first!")
        self.er.delete(expense)
        self.ob.purge(transaction_id)
        self.netting.even_out(o.contact_id for o in owed)
        return True

    def convert(
        self,
        transaction_id: UUID,
        data: SharedExpenseCreate,
        comment: str | None,
        tags: builtins.list[str],
        related_id: UUID | None,
        envelopes: builtins.list[EnvelopePart] | None = None,
    ) -> SharedExpenseRead:
        """Make an existing entry a bill shared with contacts, in place: it keeps its id, tags and related link, its lines
        become the shared bill's (its categories kept, unless `data.spent` names others, and its envelopes unless
        `envelopes` says others, both cut down to the owner's share), and the shares and obligations are made. An entry
        that already is a shared bill is re-recorded with the new rows (until something was paid back)."""
        plan = self._plan(data)
        self._check_spent(data.spent)
        lines = self._lines(plan, data, data.spent or self._spent_now(transaction_id))
        try:
            self.detach(transaction_id)
            expense = self._store(plan)
            self._confirm(
                expense,
                plan,
                lines,
                None,
                comment,
                onto=transaction_id,
                tags=tags,
                related_id=related_id,
                envelopes=envelopes,
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return self._read(expense)

    def cancel(self, expense_id: UUID) -> None:
        """Remove a draft, or reverse a confirmed expense for good (its entry and what it left owed go too). A
        confirmed one is refused once anything was settled against what it left owed."""
        expense = self._get(expense_id, lock=True)
        entry_id = expense.transaction_id
        try:
            obligations = self.ob.obligations(source_transaction_id=entry_id, lock=True) if entry_id else []
            if entry_id is not None:
                self.netting.release([o.id for o in obligations])
                if self.ob.any_settled(obligations):
                    raise ReversalBlockedError("something was settled against this: reverse the settlement first!")
            self.er.delete(expense)
            if entry_id is not None:
                self.ob.purge(entry_id)
                self.transactions.delete(entry_id, commit=False)
                self.netting.even_out(o.contact_id for o in obligations)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
