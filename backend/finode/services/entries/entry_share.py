"""A bill or an income shared with contacts, as the Add screen's Split describes it (/api/entries), turned into what the sharing services record, and back into the form's starting values for an edit.

The rules are the form's: a box left empty is not given. A bill was paid by you, from the accounts of the form's rows;
what landed in your account from an income is whatever the people did not receive for you."""

from collections.abc import Set
from decimal import Decimal
from uuid import UUID

from ...models.transaction import PostingSide
from ...schemas.entry import ContactShare, EntryForm, ExpenseShare, IncomePart, IncomeShare
from ...schemas.shared_expense import ParticipantIn, PaymentIn, SharedExpenseCreate, SharedExpenseRead, SpentIn
from ...schemas.shared_income import IncomeDepositIn, IncomePartIn, SharedIncomeCreate, SharedIncomeRead
from ..contacts.contact_errors import ContactNotFoundError


def _total(form: EntryForm) -> Decimal:
    if form.total is None:
        raise ValueError("amount is required!")
    return form.total


def _check_contacts(ids: list[UUID], contacts: Set[UUID]) -> None:
    """Only the person's own contacts can share a bill or an income."""
    if any(i not in contacts for i in ids):
        raise ContactNotFoundError


def _dated(form: EntryForm) -> dict:
    return {"date": form.date} if form.date else {}


def _paid_from(form: EntryForm) -> list[PaymentIn]:
    """The accounts a bill was paid from: the form's From rows."""
    rows = [r for r in form.rows if r.side == PostingSide.CREDIT]
    payments = [
        PaymentIn(account_id=r.choice, amount=r.amount, posted_on=r.posted_on) for r in rows if r.choice is not None
    ]
    if not payments or len(payments) != len(rows):
        raise ValueError("choose the account you paid from!")
    return payments


def expense_create(
    form: EntryForm, share: ExpenseShare, contacts: Set[UUID], *, saving: bool = True
) -> SharedExpenseCreate:
    """The shared bill the form describes. `contacts` are the person's own contacts. A preview (`saving` false) needs no
    account."""
    _check_contacts([p.contact_id for p in share.contacts], contacts)
    total = _total(form)
    if not share.contacts:
        raise ValueError("choose who shares it!")
    valued = share.method != "equal"
    participants = [ParticipantIn(is_self=True, value=share.self_value if valued else None)] + [
        ParticipantIn(contact_id=p.contact_id, value=p.value if valued else None) for p in share.contacts
    ]
    return SharedExpenseCreate(
        description=(form.payee or "").strip() or "Shared bill",
        total_amount=total,
        split_method=share.method,
        participants=participants,
        payments=_paid_from(form) if saving else [],
        spent=[
            SpentIn(category_id=r.choice, amount=r.amount)
            for r in form.rows
            if r.side == PostingSide.DEBIT and r.amount > 0
        ],
        **_dated(form),
    )


def income_create(form: EntryForm, share: IncomeShare, contacts: Set[UUID]) -> SharedIncomeCreate:
    """The shared income the form describes. `contacts` are the person's own contacts."""
    _check_contacts([p.contact_id for p in share.contacts], contacts)
    total = _total(form)
    theirs = [
        IncomePartIn(contact_id=p.contact_id, amount=p.theirs)
        for p in share.contacts
        if p.theirs is not None and p.theirs > 0
    ]
    got = [
        IncomePartIn(contact_id=p.contact_id, amount=p.received)
        for p in share.contacts
        if p.received is not None and p.received > 0
    ]
    landed = total - sum((g.amount for g in got), Decimal(0))
    if landed > 0 and not share.account_id:
        raise ValueError("choose the account it was paid into!")
    deposits = [IncomeDepositIn(account_id=share.account_id, amount=landed)] if landed > 0 and share.account_id else []
    return SharedIncomeCreate(
        description=(form.payee or "").strip() or "Shared income",
        total_amount=total,
        category_id=share.category_id,
        theirs=theirs,
        received_by=got,
        deposits=deposits,
        **_dated(form),
    )


def expense_start(bill: SharedExpenseRead | None, with_id: UUID | None = None) -> ExpenseShare:
    """What the Split editor starts with: the shared bill being edited, or one person ticked (opened from their
    page)."""
    if bill is None:
        return ExpenseShare(contacts=[ContactShare(contact_id=with_id)] if with_id else [])
    valued = bill.split_method != "equal"
    shares = {s.contact_id: s for s in bill.shares}
    mine = shares.get(None)
    return ExpenseShare(
        method=bill.split_method,
        self_value=mine.share_value if valued and mine else None,
        contacts=[
            ContactShare(
                contact_id=contact_id,
                value=s.share_value if valued else None,
            )
            for contact_id, s in shares.items()
            if contact_id is not None
        ],
    )


def income_start(shared: SharedIncomeRead | None) -> IncomeShare:
    """What the income Split editor starts with: the shared income being edited, or nothing."""
    if shared is None:
        return IncomeShare()
    theirs = {p.contact_id: p.amount for p in shared.theirs}
    received = {p.contact_id: p.amount for p in shared.received_by}
    return IncomeShare(
        category_id=shared.category_id,
        account_id=next((d.account_id for d in shared.deposits), None),
        contacts=[
            IncomePart(contact_id=c, theirs=theirs.get(c), received=received.get(c)) for c in {**theirs, **received}
        ],
    )
