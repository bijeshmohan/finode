"""Saving an entry from the Add screen, whatever it turns out to be: an ordinary entry (its rows' categories posting on
Expenses or Income), money to or from a contact (a loan, a borrowing, paying back what is owed), or an expense or income
that names a contact as a gift, or a bill or an income shared with contacts (the form's Split: entry_share turns it into
what expense_sharing and income_sharing record). Editing first releases what the entry was (a loan, a shared bill,
shared income), and rolls all of it back when the new version is refused. /api/entries saves through here."""

from collections.abc import Iterable, Mapping
from uuid import UUID

from pydantic import ValidationError

from ...clock import local_today
from ...models.transaction import PostingSide
from ...schemas.contact import TransferCreate
from ...schemas.entry import EntryForm, EntryRow, EntrySaved, ExpenseShare
from ...schemas.transaction import PostingBase, PostingCreate, TransactionCreate, TransactionUpdate
from ..contacts.contact import ContactService
from ..contacts.expense_sharing import ExpenseSharingService
from ..contacts.income_sharing import IncomeSharingService
from ..contacts.transfer import TransferService
from ..ledger.account import AccountService
from ..ledger.category import CategoryService
from ..ledger.transaction import TransactionService
from ..pages.contacts_view import reverse
from .entry_share import expense_create, income_create
from .validation import validation_message

ASSET_LIKE = ("Assets", "Liabilities")


def root_of(roots: Mapping[UUID, str], account_id: UUID | None) -> str | None:
    """The top-level account (Assets, Expenses…) of a line's account; none for a line that names only a category."""
    return roots.get(account_id) if account_id is not None else None


def infer_kind(postings: Iterable[PostingBase | PostingCreate], roots: Mapping[UUID, str]) -> str:
    """What a set of postings is, for the form's Expense / Income / Transfer buttons: an expense is money from
    assets or liabilities into expenses, income comes from income into them, a transfer is between them;
    anything else (equity, refunds, mixed) is "other", which offers every account."""
    credit = {root_of(roots, p.account_id) for p in postings if p.side == PostingSide.CREDIT}
    debit = {root_of(roots, p.account_id) for p in postings if p.side == PostingSide.DEBIT}
    if debit == {"Expenses"} and credit and credit <= set(ASSET_LIKE):
        return "expense"
    if credit == {"Income"} and debit and debit <= set(ASSET_LIKE):
        return "income"
    if credit and debit and credit <= set(ASSET_LIKE) and debit <= set(ASSET_LIKE):
        return "transfer"
    return "other"


def named_contact(contact: UUID | None, kind: str) -> tuple[UUID | None, str]:
    """The person an expense or income names as its payee (the `@` in the payee field), and which way the gift went."""
    if contact is None:
        return None, "sent"
    if kind not in ("expense", "income"):
        raise ValueError("a contact can be named on an expense or an income only: use a transfer to lend or borrow!")
    return contact, "sent" if kind == "expense" else "received"


def no_envelopes(form: EntryForm, what: str) -> None:
    """The form chooses envelopes for ordinary entries, bills, and money that crosses the budget's edge to or from a
    contact; what is shared income is filed from its page, and what stays inside the budget needs none."""
    if form.envelopes:
        raise ValueError(f"envelopes are not chosen here for {what}: set them on the entry's page!")


def contact_transfer(contacts: set[UUID], rows: list[EntryRow], form: EntryForm) -> tuple[UUID, TransferCreate]:
    """The loan or borrowing the form describes: one person and one of your accounts, one amount. A person on the To side
    is money lent to them, on the From side money borrowed from them. Kept outside the budget (`form.outside`), the
    person's row may carry the category of the crossing."""
    mine = [r for r in rows if r.choice not in contacts]
    theirs = [r for r in rows if r.choice in contacts]
    if len(rows) != 2 or len(theirs) != 1 or len(mine) != 1 or theirs[0].side == mine[0].side:
        raise ValueError("a contact goes on one side, one of your accounts on the other, for one amount!")
    contact = theirs[0].choice
    if contact is None or mine[0].choice is None:
        raise ValueError("a contact goes on one side, one of your accounts on the other, for one amount!")
    if theirs[0].amount != mine[0].amount:
        raise ValueError("the amount to or from a contact must be the same on both sides!")
    sent = theirs[0].side == PostingSide.DEBIT  # the money goes to them
    data: dict[str, object] = {
        "direction": "sent" if sent else "received",
        "purpose": "loan" if sent else "borrowing",
        "amount": theirs[0].amount,
        "account_id": mine[0].choice,
        "description": (form.comment or "").strip() or None,
        "outside": form.outside,
    }
    if form.outside:
        data["category_id"] = theirs[0].category_id
    elif theirs[0].category_id is not None:
        raise ValueError("money lent or borrowed inside the budget is a transfer: it takes no category!")
    if form.date:
        data["date"] = form.date  # without one, the transfer is dated today
    return contact, TransferCreate.model_validate(data)


def postings_of(
    rows: list[EntryRow], places: Mapping[UUID, UUID], blank: Mapping[PostingSide, UUID] | None = None
) -> list[PostingCreate]:
    """The rows as postings: a row whose choice is a category (a key of `places`: category id -> the Expenses or Income
    account it posts to) is a line on that account labelled with the category. A row with no choice (`blank`: side ->
    the Expenses or Income account) is a line on Expenses (To) or Income (From) with no category."""
    out = []
    for row in rows:
        if row.choice is None:
            if blank is None:
                raise ValueError("every posting needs an account!")
            account_id, category_id = blank[row.side], None
        else:
            account_id = places.get(row.choice, row.choice)
            category_id = row.choice if row.choice in places else row.category_id
        out.append(
            PostingCreate(
                account_id=account_id,
                side=row.side,
                amount=row.amount,
                category_id=category_id,
                posted_on=row.posted_on,
            )
        )
    return out


def check_blank(rows: list[EntryRow], contacts: set[UUID]) -> None:
    """A row may go without a category (2026-12-13, the owner's choice: recording and saying what it was for are two
    steps). On an entry that touches the budget its line is saved as Uncategorised and waits under To sort to be filed
    (services/ledger/categorise.py); on money that stays outside the budget (on a Reserve or a Loan alone: interest added to a
    loan) it has no category at all. An entry with a contact on it (a loan, a gift) still says what it was for."""
    if all(r.choice is not None for r in rows):
        return
    if any(r.choice in contacts for r in rows):
        raise ValueError("say what it was for: pick a category. Money with a contact always names one!")


class EntryService:
    def __init__(
        self,
        transactions: TransactionService,
        accounts: AccountService,
        categories: CategoryService,
        contacts: ContactService,
        transfers: TransferService,
        expenses: ExpenseSharingService,
        incomes: IncomeSharingService,
    ):
        self.transactions = transactions
        self.accounts = accounts
        self.categories = categories
        self.contacts = contacts
        self.transfers = transfers
        self.expenses = expenses
        self.incomes = incomes

    def category_places(self) -> dict[UUID, UUID]:
        """Where a line labelled with each category posts: the Expenses account for a spending one, Income for an
        earning one."""
        roots = {a.name: a.id for a in self.accounts.list() if a.parent_id is None}
        return {
            c.id: roots["Expenses" if c.kind == "expense" else "Income"]
            for c in self.categories.list(include_closed=True)
        }

    def blank_places(self) -> dict[PostingSide, UUID]:
        """Where a row with no category posts: Expenses on the To side, Income on the From side."""
        roots = {a.name: a.id for a in self.accounts.list() if a.parent_id is None}
        return {PostingSide.DEBIT: roots["Expenses"], PostingSide.CREDIT: roots["Income"]}

    def check_blank(self, rows: list[EntryRow]) -> None:
        check_blank(rows, self._contacts())

    def postings(self, rows: list[EntryRow]) -> list[PostingCreate]:
        self.check_blank(rows)
        return postings_of(rows, self.category_places(), self.blank_places())

    def _contacts(self) -> set[UUID]:
        return {c.id for c in self.contacts.everyone()} if self.contacts.has_any() else set()

    @staticmethod
    def _contact_envelopes(form: EntryForm) -> None:
        """Money with a contact kept outside the budget leaves the budget or comes back into it, so envelopes pay for it
        or get it back (the owner's choice, 2026-12-30); inside, none of it leaves."""
        if not form.outside:
            no_envelopes(form, "money moved to or from a contact inside the budget")

    def _shared_id(self, transaction_id: UUID | None) -> UUID:
        if transaction_id is None:  # a confirmed bill always has its entry
            raise ValueError("the shared bill has no entry!")
        return transaction_id

    def _create_shared(
        self, form: EntryForm, contacts: set[UUID], key: str | None, transaction_id: UUID | None
    ) -> EntrySaved:
        comment = (form.comment or "").strip() or None
        if isinstance(form.share, ExpenseShare):
            bill = self.expenses.create(
                expense_create(form, form.share, contacts),
                key=key,
                comment=comment,
                tags=form.tags,
                related_id=form.related_id,
                envelopes=form.envelopes,
                transaction_id=transaction_id,
            )
            return EntrySaved(transaction_id=self._shared_id(bill.transaction_id), recorded="expense-shared")
        if form.share is None:
            raise ValueError("nothing is shared!")
        no_envelopes(form, "income shared with contacts")
        income = self.incomes.create(
            income_create(form, form.share, contacts),
            key=key,
            comment=comment,
            tags=form.tags,
            related_id=form.related_id,
            transaction_id=transaction_id,
        )
        return EntrySaved(transaction_id=income.transaction_id, recorded="income-shared")

    def _replay(self, transaction_id: UUID) -> EntrySaved:
        """What an entry saved earlier with the same key was recorded as, read back instead of saving it twice."""
        purposes = {r.purpose for r in self.contacts.made_of(transaction_id)}
        if "expense" in purposes:
            return EntrySaved(transaction_id=transaction_id, recorded="expense-shared")
        if "income" in purposes:
            return EntrySaved(transaction_id=transaction_id, recorded="income-shared")
        return EntrySaved(transaction_id=transaction_id, recorded="transfer" if purposes else "transaction")

    def _update_shared(
        self, transaction_id: UUID, form: EntryForm, contacts: set[UUID], purposes: set[str]
    ) -> EntrySaved:
        comment = (form.comment or "").strip() or None
        if form.date is None:  # without one, the entry keeps its own (as an ordinary edit does)
            entry = self.transactions.read(transaction_id)
            if entry is None:
                raise LookupError("transaction not found")
            form = form.model_copy(update={"date": entry.date})
        if isinstance(form.share, ExpenseShare):
            self.release(transaction_id, purposes, "bill")
            self.expenses.convert(
                transaction_id,
                expense_create(form, form.share, contacts),
                comment,
                form.tags,
                form.related_id,
                form.envelopes,
            )
            return EntrySaved(transaction_id=transaction_id, recorded="expense-shared")
        if form.share is None:
            raise ValueError("nothing is shared!")
        no_envelopes(form, "income shared with contacts")
        self.release(transaction_id, purposes, "income")
        self.incomes.convert(
            transaction_id, income_create(form, form.share, contacts), comment, form.tags, form.related_id
        )
        return EntrySaved(transaction_id=transaction_id, recorded="income-shared")

    def create(self, form: EntryForm, key: str | None = None, transaction_id: UUID | None = None) -> EntrySaved:
        """Record a new entry. Nothing is kept when any part of it is refused. `key` (the client's idempotency key, such
        as a phone sending what it saved while offline) is remembered with the entry, in the same commit: the same key
        again answers with that entry instead of a second one. `transaction_id` is the id a phone gave an entry it
        saved in its own books first (services/sync/phone.py)."""
        if key and (found := self.transfers.ob.request(key)) is not None:
            return self._replay(found.transaction_id)
        contacts = self._contacts()
        try:
            if form.share is not None:
                return self._create_shared(form, contacts, key, transaction_id)
            if contacts & {r.choice for r in form.rows}:
                if form.tags or form.related_id:
                    raise ValueError("tags and related entries are not available for money moved to or from a contact!")
                self._contact_envelopes(form)
                contact, data = contact_transfer(contacts, form.rows, form)
                made = self.transfers.move(contact, data, key, transaction_id, form.envelopes)
                return EntrySaved(transaction_id=made, recorded="transfer")
            gift, way = named_contact(form.payee_contact, form.kind)
            entry = self.transactions.create(
                TransactionCreate(
                    date=form.date or local_today(),
                    payee=(form.payee or "").strip() or None,
                    comment=(form.comment or "").strip() or None,
                    postings=self.postings(form.rows),
                    related_id=form.related_id,
                    tags=form.tags,
                    envelopes=form.envelopes or [],
                ),
                commit=False,
                transaction_id=transaction_id,
            )
            if gift is not None:
                self.transfers.name_gift(entry.id, gift, way)
            self.transfers.remember(key, entry.id)
            self.transactions.save()
            return EntrySaved(transaction_id=entry.id, recorded="transaction")
        except ValidationError as e:
            self.transactions.discard()
            raise ValueError(validation_message(e)) from None
        except Exception:
            self.transactions.discard()
            raise

    def delete(self, transaction_id: UUID) -> bool:
        """Delete an entry for good, or undo what was done with a contact the way its kind is undone. False when it is not
        there."""
        done = self.contacts.made_of(transaction_id)
        if not done:
            return self.transactions.delete(transaction_id) is not None
        reverse(
            done[0].purpose, transaction_id, self.transfers.settlements, self.incomes, self.expenses, self.transfers
        )
        return True

    def release(self, transaction_id: UUID, purposes: set[str], keep: str) -> None:
        """Before an entry made through contacts is saved as something else, what it was goes: a loan or borrowing, a bill
        shared with contacts, or income shared with contacts. `keep` names what it is about to become when that replaces the
        old records itself ("loan", "bill" or "income"). Anything else a person made is not edited here. The caller rolls
        back if what follows fails."""
        if not purposes:
            return
        if purposes == {"expense"}:
            if keep != "bill":
                self.expenses.detach(transaction_id)
        elif purposes == {"income"}:
            if keep != "income":
                self.incomes.detach(transaction_id)
        elif purposes <= {"loan", "borrowing"}:
            if keep != "loan":
                self.transfers.detach(transaction_id)
        else:
            raise ValueError(
                "only a loan, a borrowing, or a bill or income shared with contacts can be changed here: use the "
                "contact's page!"
            )

    def update(self, transaction_id: UUID, form: EntryForm) -> EntrySaved:
        """Change an entry into what the form now says, releasing what it was first; all of it or nothing."""
        contacts = self._contacts()
        purposes = {r.purpose for r in self.contacts.made_of(transaction_id)}
        try:
            if form.share is not None:
                return self._update_shared(transaction_id, form, contacts, purposes)
            if contacts & {r.choice for r in form.rows}:
                # A person on one side of a transfer: the entry becomes (or stays) a loan or a borrowing, in place.
                self._contact_envelopes(form)
                self.release(transaction_id, purposes, "loan")
                contact, loan = contact_transfer(contacts, form.rows, form)
                self.transfers.convert(transaction_id, contact, loan, form.tags, form.related_id, form.envelopes)
                return EntrySaved(transaction_id=transaction_id, recorded="transfer")
            self.release(transaction_id, purposes, "")  # edited back into an ordinary entry
            gift, way = named_contact(form.payee_contact, form.kind)
            if gift is not None or self.transfers.gift_of(transaction_id) is not None:
                self.transfers.name_gift(transaction_id, gift, way)  # saved with the entry below
            changes: dict[str, object] = {
                "payee": (form.payee or "").strip() or None,
                "comment": (form.comment or "").strip() or None,
                "postings": self.postings(form.rows),
                "related_id": form.related_id,
                "tags": form.tags,
            }
            if form.envelopes is not None:
                changes["envelopes"] = form.envelopes
            if form.date:
                changes["date"] = form.date  # without one, the entry keeps its own
            self.transactions.update(transaction_id, TransactionUpdate.model_validate(changes))
            return EntrySaved(transaction_id=transaction_id, recorded="transaction")
        except ValidationError as e:
            self.transactions.discard()
            raise ValueError(validation_message(e)) from None
        except ValueError as e:
            self.transactions.discard()
            if "not found" in str(e) and f"'{transaction_id}'" in str(e):
                raise LookupError("transaction not found") from None
            raise
        except Exception:
            self.transactions.discard()
            raise
