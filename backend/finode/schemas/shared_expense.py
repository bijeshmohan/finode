"""What the API takes and returns for an expense split with contacts: who shares it, what you paid, what each owes."""

from datetime import date as Date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from ..clock import local_today
from .day import Day
from .transaction import _tidy_payee

SplitMethod = Literal["equal", "exact", "percentage", "shares"]
ExpenseStatus = Literal["draft", "confirmed"]


def _positive(value: Decimal) -> Decimal:
    if value <= 0:
        raise ValueError("amount must be positive!")
    return value


class ParticipantIn(BaseModel):
    """Who shares the expense: you (`is_self`) or a contact. `value` is what the split method needs: nothing for an
    equal split, the weight for `shares`, the percentage for `percentage` or the amount for `exact`."""

    is_self: bool = False
    contact_id: UUID | None = None
    value: Decimal | None = Field(default=None, decimal_places=8, max_digits=24)

    @model_validator(mode="after")
    def _one_of_you_or_a_contact(self) -> ParticipantIn:
        if self.is_self == (self.contact_id is not None):
            raise ValueError("a participant is either you (is_self) or a contact (contact_id)!")
        return self


class PaymentIn(BaseModel):
    """What you paid, from which of your accounts."""

    account_id: UUID
    amount: Decimal = Field(decimal_places=8, max_digits=24)
    # The day the account posts it, when it is not the entry's own.
    posted_on: Day | None = None

    _positive = field_validator("amount")(_positive)


class SpentIn(BaseModel):
    """A category of your own share. The amounts only say the proportions, so they need not add up to the share."""

    category_id: UUID | None = None  # none: waits on Expenses
    amount: Decimal = Field(decimal_places=8, max_digits=24)

    _positive = field_validator("amount")(_positive)


class SharedExpenseCreate(BaseModel):
    description: str = Field(max_length=40)
    total_amount: Decimal = Field(decimal_places=8, max_digits=24)
    date: Day = Field(default_factory=local_today)
    split_method: SplitMethod = "equal"
    participants: list[ParticipantIn] = Field(min_length=2)
    # The accounts you paid the whole bill from.
    payments: list[PaymentIn] = Field(default_factory=list)
    # What your own share was for; empty: what the entry already says, else it waits to be categorised.
    spent: list[SpentIn] = Field(default_factory=list)

    @field_validator("description")
    @classmethod
    def _clean_description(cls, value: str) -> str:
        tidy = _tidy_payee(value)
        if not tidy:
            raise ValueError("a shared expense needs a description!")
        return tidy

    _positive = field_validator("total_amount")(_positive)


class ShareRead(BaseModel):
    is_self: bool
    contact_id: UUID | None
    name: str
    share_amount: Decimal
    # The percentage, weight or amount the share was worked out from.
    share_value: Decimal | None


class OwedRead(BaseModel):
    contact_id: UUID
    name: str
    direction: Literal["receivable", "payable"]
    amount: Decimal


class ExpensePreview(BaseModel):
    description: str
    total_amount: Decimal
    date: Date
    split_method: SplitMethod
    # What your own share comes to: the only part that counts against your budget.
    user_share: Decimal
    shares: list[ShareRead]
    # What each contact owes you for it, and in all.
    owed: list[OwedRead]
    others_owe: Decimal


class SharedContactRead(BaseModel):
    """A contact a bill was shared with, and how it stands between you now."""

    contact_id: UUID
    name: str
    share: Decimal
    # receivable: they owe you for it; payable: you owe them (a bill recorded before 2026-12-22 that they paid).
    direction: Literal["receivable", "payable"]
    # What is still owed on this bill.
    outstanding: Decimal
    # The day the last of it was paid back (or evened out); none while something is owed, or when nothing ever was.
    settled_on: Date | None


class SharedWithRead(BaseModel):
    """Who a bill was shared with, for the entry's own page."""

    your_share: Decimal
    # What they still owe you for it, together.
    still_owed: Decimal
    contacts: list[SharedContactRead]


class SharedExpenseRead(ExpensePreview):
    id: UUID
    status: ExpenseStatus
    # The ledger entry, once confirmed.
    transaction_id: UUID | None
    # A contact paid some of it (a bill recorded before 2026-12-22, when that could be said): read and reversed, not edited.
    paid_by_others: bool = False
