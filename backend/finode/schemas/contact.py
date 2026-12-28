"""What the API takes and returns for contacts, their transfers, opening balances, settlements and activity."""

import unicodedata
from datetime import date as Date
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from ..clock import local_today
from .day import Day

MAX_NAME = 30  # kept from when "Due from " took 9 of an account name's 40 characters


def clean_contact_name(value: str) -> str:
    """A contact's name as kept: trimmed, visible, on one line, without ':' (it becomes part of two account names)."""
    value = value.strip()
    if not value or all(unicodedata.category(c) in ("Cf", "Zs", "Zl", "Zp") for c in value):
        raise ValueError("name must not be empty!")
    if any(unicodedata.category(c) == "Cc" for c in value):
        raise ValueError("name must be on one line, without control characters!")
    if ":" in value:
        raise ValueError("name must not contain ':'!")
    return value


def _tidy(value: str | None) -> str | None:
    """A blank detail is none."""
    return (value or "").strip() or None


class ContactBase(BaseModel):
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=30)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("email", "phone", "notes")
    @classmethod
    def _blank_is_none(cls, value: str | None) -> str | None:
        return _tidy(value)


class ContactNew(ContactBase):
    name: str = Field(max_length=MAX_NAME)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return clean_contact_name(value)


class ContactCreate(ContactNew):
    # What they already owed, recorded with them (both or neither; see contacts_view.add_contact).
    opening: OpeningBalanceCreate | None = None


class ContactUpdate(ContactBase):
    # Only what is sent changes; null clears email, phone and notes.
    name: str | None = Field(default=None, max_length=MAX_NAME)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("name must not be empty!")
        return clean_contact_name(value)


class ContactRead(ContactBase):
    id: UUID
    name: str
    archived: bool
    archived_at: datetime | None
    # The ledger accounts behind the contact, inside the budget: Assets:Cash:Contacts:X (they owe you) and
    # Liabilities:Credit:Contacts:X (you owe them); and outside it (a large loan): the same under Reserve
    # and Loan.
    receivable_account_id: UUID
    payable_account_id: UUID
    receivable_outside_account_id: UUID
    payable_outside_account_id: UUID
    # What the books say (entries dated ahead included): `receivable` is what they owe you, `payable` what you owe them,
    # both inside the budget; `receivable_outside` and `payable_outside` the same outside it; `net` all four together
    # (above zero they owe you).
    receivable: Decimal
    payable: Decimal
    receivable_outside: Decimal
    payable_outside: Decimal
    net: Decimal
    # The day of the latest thing done with them.
    last_activity: Date | None


class ContactDeleteResult(BaseModel):
    # "deleted" (no money ever moved: gone for good) or "archived" (it has history: kept, no longer offered).
    outcome: Literal["deleted", "archived"]
    contact: ContactRead


ObligationDirection = Literal["receivable", "payable"]
TransferDirection = Literal["sent", "received"]
TransferPurpose = Literal["loan", "borrowing", "advance", "gift"]


class TransferCreate(BaseModel):
    """Money sent to a contact (a loan, an advance, a gift) or received from one (a borrowing, an advance, a gift)."""

    direction: TransferDirection
    purpose: TransferPurpose
    amount: Decimal = Field(decimal_places=8, max_digits=24)
    date: Day = Field(default_factory=local_today)
    # Your own account the money leaves (sent) or arrives in (received).
    account_id: UUID
    description: str | None = Field(default=None, max_length=200)
    # A gift is spending (sent) or income (received) under this category; none means Uncategorised. A loan or borrowing
    # takes one only outside the budget, when the money crosses its edge (from or into a Cash or Credit account): what it
    # was for going out (Lent), where it came from coming in (Borrowed).
    category_id: UUID | None = None
    # A loan or borrowing kept outside the budget (on the contact's Reserve or Loan account), such as a large loan to family.
    outside: bool = False

    @field_validator("amount")
    @classmethod
    def _positive(cls, value: Decimal) -> Decimal:
        if value <= 0:
            raise ValueError("amount must be positive!")
        return value

    @field_validator("description")
    @classmethod
    def _tidy_description(cls, value: str | None) -> str | None:
        return _tidy(value)


class OpeningBalanceCreate(BaseModel):
    """What a contact already owed before finode: they owe you (`receivable`) or you owe them (`payable`). None of your
    own accounts move; the contact's accounts are inside the budget, so it counts in Unallocated."""

    direction: ObligationDirection
    amount: Decimal = Field(decimal_places=8, max_digits=24)
    # Since when (it is the day the amount is dated, nothing else).
    date: Day = Field(default_factory=local_today)
    description: str | None = Field(default=None, max_length=200)
    # Owed outside the budget (a large loan): it does not count in Unallocated.
    outside: bool = False

    @field_validator("amount")
    @classmethod
    def _positive(cls, value: Decimal) -> Decimal:
        if value <= 0:
            raise ValueError("amount must be positive!")
        return value

    @field_validator("description")
    @classmethod
    def _tidy_description(cls, value: str | None) -> str | None:
        return _tidy(value)


ContactCreate.model_rebuild()


class ForgiveCreate(BaseModel):
    """Letting a debt go. `receivable`: what the contact owes you and you will not ask back, spent in an Expense
    category (Gifts given). `payable`: what you owed them and they let you off, income in an Income category (Gifts
    received). It clears what is owed oldest first, never beyond it, and moves the budget through the category."""

    direction: ObligationDirection
    amount: Decimal = Field(decimal_places=8, max_digits=24)
    # Optional: none leaves the line on the Expenses or Income root, waiting to be categorised.
    category_id: UUID | None = None
    date: Day = Field(default_factory=local_today)
    description: str | None = Field(default=None, max_length=200)
    # What is owed outside the budget rather than inside it.
    outside: bool = False

    @field_validator("amount")
    @classmethod
    def _positive(cls, value: Decimal) -> Decimal:
        if value <= 0:
            raise ValueError("amount must be positive!")
        return value

    @field_validator("description")
    @classmethod
    def _tidy_description(cls, value: str | None) -> str | None:
        return _tidy(value)


class OpeningBalanceUpdate(BaseModel):
    """Changes to an opening balance: only what is sent changes. Once part of it has been paid back, the amount cannot go
    below that and who owes whom cannot change. `description` null clears the note."""

    direction: ObligationDirection | None = None
    amount: Decimal | None = Field(default=None, decimal_places=8, max_digits=24)
    date: Day | None = None
    description: str | None = Field(default=None, max_length=200)

    @field_validator("amount")
    @classmethod
    def _positive(cls, value: Decimal | None) -> Decimal | None:
        if value is not None and value <= 0:
            raise ValueError("amount must be positive!")
        return value

    @field_validator("description")
    @classmethod
    def _tidy_description(cls, value: str | None) -> str | None:
        return _tidy(value)


class TransferRead(BaseModel):
    # The ledger entry that records it.
    id: UUID
    contact_id: UUID
    direction: TransferDirection
    purpose: TransferPurpose | Literal["opening"]
    amount: Decimal
    date: Date
    account_id: UUID | None
    description: str | None
    # The amount it left owed either way (none for a gift).
    obligation_id: UUID | None
    # Whether it is owed outside the budget.
    outside: bool = False


ObligationSource = Literal["shared_expense", "shared_income", "loan", "borrowing", "advance", "opening"]


class ObligationRead(BaseModel):
    id: UUID
    contact_id: UUID
    source_transaction_id: UUID
    source_type: ObligationSource
    direction: ObligationDirection
    # Owed outside the budget (on the contact's Reserve or Loan account) rather than inside it.
    outside: bool = False
    # What the entry was called ("Dinner", "Personal loan") and when it happened.
    description: str | None
    date: Date
    original_amount: Decimal
    settled_amount: Decimal
    outstanding_amount: Decimal
    status: Literal["open", "partially_settled", "settled"]


SettlementDirection = Literal["received", "sent"]
ExcessUse = Literal["loan", "borrowing", "advance", "gift"]


class AllocationIn(BaseModel):
    obligation_id: UUID
    amount: Decimal = Field(decimal_places=8, max_digits=24)

    @field_validator("amount")
    @classmethod
    def _positive(cls, value: Decimal) -> Decimal:
        if value <= 0:
            raise ValueError("amount must be positive!")
        return value


class SettlementCreate(BaseModel):
    """Money a contact pays back (`received`, clearing what they owe you) or you pay them (`sent`, clearing what you
    owe them)."""

    direction: SettlementDirection
    amount: Decimal = Field(decimal_places=8, max_digits=24)
    date: Day = Field(default_factory=local_today)
    # Your own account the money arrives in (received) or leaves (sent).
    account_id: UUID
    # fifo: the oldest amounts owed are cleared first. manual: `allocations` say which and how much.
    allocation_method: Literal["fifo", "manual"] = "fifo"
    allocations: list[AllocationIn] = Field(default_factory=list)
    description: str | None = Field(default=None, max_length=200)
    # More than is owed is never swallowed: say what the rest is. Received: `borrowing` or `advance` (you now owe them)
    # or `gift`; sent: `loan` or `advance` (they now owe you) or `gift`.
    excess_as: ExcessUse | None = None
    # A gift's category (none means Uncategorised).
    excess_category_id: UUID | None = None
    # Settle what is owed outside the budget rather than inside it. Money from or into a Cash or Credit account then
    # crosses the budget's edge: a transfer that needs no category (`category_id` is still taken and is ignored).
    outside: bool = False
    category_id: UUID | None = None

    @field_validator("amount")
    @classmethod
    def _positive(cls, value: Decimal) -> Decimal:
        if value <= 0:
            raise ValueError("amount must be positive!")
        return value

    @field_validator("description")
    @classmethod
    def _tidy_description(cls, value: str | None) -> str | None:
        return _tidy(value)


class AllocationRead(BaseModel):
    obligation_id: UUID
    # What was owed on it before this settlement, how much this one clears and what is left.
    outstanding_before: Decimal
    amount: Decimal
    outstanding_after: Decimal


class SettlementPreview(BaseModel):
    direction: SettlementDirection
    amount: Decimal
    allocations: list[AllocationRead]
    # What the settlement clears, what is left over and what that was said to be.
    allocated: Decimal
    excess: Decimal
    excess_as: ExcessUse | None
    # Still owed on this side after the settlement.
    remaining: Decimal


class SettlementRead(BaseModel):
    # The ledger entry that records it.
    id: UUID
    contact_id: UUID
    direction: SettlementDirection
    amount: Decimal
    date: Date
    account_id: UUID | None
    description: str | None
    allocations: list[AllocationRead]
    excess: Decimal
    excess_as: ExcessUse | None
    # The new amount owed the excess left, when it became a loan, borrowing or advance.
    excess_obligation_id: UUID | None
    # Whether it settled what was owed outside the budget.
    outside: bool = False


ActivityPurpose = Literal[
    "loan", "borrowing", "advance", "gift", "expense", "settlement", "opening", "netoff", "income", "forgiven"
]


class ActivityRead(BaseModel):
    transaction_id: UUID
    date: Date
    purpose: ActivityPurpose
    direction: Literal["sent", "received"]
    # A transfer or settlement: what moved. A shared expense: the contact's share of it.
    amount: Decimal
    description: str | None
    # Done with what is owed outside the budget (the contact's Reserve or Loan accounts).
    outside: bool = False


class ActivityPage(BaseModel):
    total: int
    items: list[ActivityRead]


class ContactSummary(BaseModel):
    contact_id: UUID
    # The ledger is the authority: receivable and payable are the balances of the contact's accounts, inside the budget
    # and outside it together.
    total_receivable: Decimal
    total_payable: Decimal
    net_balance: Decimal
    # Over everything ever done with the contact.
    total_lent: Decimal
    total_borrowed: Decimal
    total_expenses_shared: Decimal
    total_settlements: Decimal
    open_obligations: int
    recent: list[ActivityRead]
