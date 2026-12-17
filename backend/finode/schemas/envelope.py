"""What the API takes and returns for envelopes: balances, Unallocated, an envelope's register, fills and moves."""

from datetime import date as Date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from .day import Day

# Figures worked out by the server: no digit limit (a sum may be longer than one amount can be).
Money = Field()
Amount = Field(gt=0, decimal_places=8, max_digits=24)


class EnvelopeLast(BaseModel):
    """The last thing that happened in an envelope, for its row: a fill or a spend, and when."""

    kind: Literal["fill", "spend"]
    amount: Decimal = Money
    date: Date


class EnvelopeRead(BaseModel):
    """An envelope: a spending category seen as an account outside the ledger."""

    category_id: UUID
    name: str
    icon: str
    tint: str | None = None
    # What is in it now: every fill and move in or out, less what was spent from it, since budgeting started.
    balance: Decimal = Money
    # Below zero: more was spent than was in it. It stays so until money is moved in (no monthly reset).
    short: bool
    # The last fill (for the row's bar: what is left of it) and the last fill or spend (for its second line).
    last_fill: Decimal | None = None
    last: EnvelopeLast | None = None
    closed: bool = False


class EnvelopesRead(BaseModel):
    # The day the balances are counted to (today by default).
    as_of: Date
    currency: str
    # Money in the budget's accounts (Cash, people's Inside accounts, less what is owed on Credit).
    cash: Decimal = Money
    # What is in all the envelopes together (short ones count below zero).
    in_envelopes: Decimal = Money
    # cash - in_envelopes: money not in any envelope yet. Below zero: more was put in envelopes than there is.
    unallocated: Decimal = Money
    # What the short envelopes are below zero, together (a positive figure).
    short_total: Decimal = Money
    # The first day anything was put in an envelope; spending before it is in none. Empty: never.
    started: Date | None = None
    envelopes: list[EnvelopeRead]


class EnvelopeLine(BaseModel):
    """A line of an envelope's register, with what was in the envelope after it."""

    date: Date
    kind: Literal["fill", "take_back", "move_in", "move_out", "spend", "refund"]
    # Signed: what it did to the envelope.
    amount: Decimal = Money
    balance: Decimal = Money
    # A fill or a move: its id (to edit or delete it) and the other envelope (empty: Unallocated).
    move_id: UUID | None = None
    other_category_id: UUID | None = None
    other_name: str | None = None
    note: str | None = None
    # A spend or a refund: the entry, and its payee.
    transaction_id: UUID | None = None
    payee: str | None = None


class EnvelopeDetailRead(BaseModel):
    envelope: EnvelopeRead
    currency: str
    # Newest first.
    lines: list[EnvelopeLine]


class EnvelopeMoveCreate(BaseModel):
    """Put money in an envelope (from empty: Unallocated), move it between two, or take it back (to empty)."""

    date: Day | None = None
    from_category_id: UUID | None = None
    to_category_id: UUID | None = None
    amount: Decimal = Amount
    note: str | None = Field(default=None, max_length=200)
    # Taking out more than an envelope holds makes it short: only when the person says so.
    allow_short: bool = False


class EnvelopeMoveUpdate(BaseModel):
    date: Day | None = None
    amount: Decimal | None = Field(default=None, gt=0, decimal_places=8, max_digits=24)
    note: str | None = Field(default=None, max_length=200)
    allow_short: bool = False


class EnvelopeMoveRead(BaseModel):
    id: UUID
    date: Date
    from_category_id: UUID | None
    to_category_id: UUID | None
    amount: Decimal = Money
    note: str | None = None


class EnvelopeFillMany(BaseModel):
    """Fill several envelopes at once from Unallocated (the Fill envelopes sheet): one move per envelope."""

    date: Day | None = None
    fills: dict[UUID, Decimal]
