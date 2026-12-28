"""What the Add screen saves (/api/entries): the entry's details and its rows as the person chose
them. A row names an account, a category or a contact; the server decides what that records (services/entries/entry.py)."""

from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from ..models.transaction import PostingSide
from .day import Day
from .envelope import EnvelopePart


class EntryRow(BaseModel):
    # An account, a category (the line posts on Expenses or Income with it) or a contact (a loan or a borrowing). None
    # on the category side of an entry wholly outside the budget (interest added to a loan, interest earned on a
    # reserve): the line posts on Expenses (the To side) or Income (the From side) with no category.
    choice: UUID | None = None
    side: PostingSide
    amount: Decimal
    # What a payment from the budget into an account outside it (a loan, a fund) was for.
    category_id: UUID | None = None
    # The day the account posts this line, when it is not the entry's own.
    posted_on: Day | None = None


class ContactShare(BaseModel):
    """A person a bill is shared with."""

    contact_id: UUID
    # Their share, for a split by amounts, percentages or shares (none for an equal split).
    value: Decimal | None = None


class ExpenseShare(BaseModel):
    """A bill you paid and share with contacts, as the Split form describes it. The server works out the shares and what each
    owes you. The accounts it was paid from are the form's rows."""

    kind: Literal["expense"] = "expense"
    method: Literal["equal", "exact", "percentage", "shares"] = "equal"
    self_value: Decimal | None = None
    contacts: list[ContactShare] = Field(default_factory=list)


class IncomePart(BaseModel):
    """A person an income is shared with: the part that is theirs, and what they received of it for you."""

    contact_id: UUID
    theirs: Decimal | None = None
    received: Decimal | None = None


class IncomeShare(BaseModel):
    """Income shared with contacts, as the Split form describes it."""

    kind: Literal["income"] = "income"
    category_id: UUID | None = None
    # The account it was paid into.
    account_id: UUID | None = None
    contacts: list[IncomePart] = Field(default_factory=list)


Share = Annotated[ExpenseShare | IncomeShare, Field(discriminator="kind")]


class EntryForm(BaseModel):
    kind: Literal["expense", "income", "transfer", "other"] = "other"
    date: Day | None = None
    payee: str | None = None
    comment: str | None = None
    tags: list[str] = Field(default_factory=list)
    related_id: UUID | None = None
    # The person an expense or an income names after "@": a gift to or from them, nothing owed.
    payee_contact: UUID | None = None
    rows: list[EntryRow] = Field(default_factory=list)
    # Money lent to or borrowed from a contact, kept outside the budget (their Outside account). The person's row then
    # carries a category when the money comes from or goes into a Cash or Credit account (Lent; Borrowed).
    outside: bool = False
    # A bill or an income shared with contacts (the form's Split): its amount, and how it is shared. A bill's rows on the
    # From side are the accounts it was paid from; rows on the To side, if any, are the categories of your own share. An
    # income has no rows.
    total: Decimal | None = None
    share: Share | None = None
    # How the money that leaves (or comes back into) the budget is split across envelopes, chosen on the form
    # (2026-12-24); your own share's on a shared bill. None: not said (a new entry waits to be filed, an edit keeps the
    # split it has); []: in no envelope.
    envelopes: list[EnvelopePart] | None = None


class EntrySaved(BaseModel):
    transaction_id: UUID
    # "transfer": money to or from a contact, recorded by the contacts services (a loan, a borrowing, paying back);
    # "expense-shared" / "income-shared": a bill or an income shared with contacts.
    recorded: Literal["transaction", "transfer", "expense-shared", "income-shared"]
