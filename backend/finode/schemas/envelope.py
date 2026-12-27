"""What the API takes and returns for envelopes: the envelopes themselves, balances, Unallocated, an envelope's
register, fills and moves, and how an entry is split across envelopes."""

from datetime import date as Date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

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
    """An envelope: an account outside the ledger, apart from categories."""

    envelope_id: UUID
    name: str
    # What is in it now: every fill and move in or out, less what was spent from it, since budgeting started.
    balance: Decimal = Money
    # Below zero: more was spent than was in it. It stays so until money is moved in (no monthly reset). Credit Dues:
    # it holds less than is owed on Credit accounts (money was moved out of it).
    short: bool
    # What moving in would make it not short (0 when it is not).
    to_cover: Decimal = Field(default=Decimal("0.00"))
    # Credit Dues only: what is owed on Credit accounts, which it should hold.
    owed: Decimal | None = None
    # The last fill (for the row's bar: what is left of it) and the last fill or spend (for its second line).
    last_fill: Decimal | None = None
    last: EnvelopeLast | None = None
    closed: bool = False


class EnvelopesRead(BaseModel):
    # The day the balances are counted to (today by default).
    as_of: Date
    currency: str
    # Money in the budget's accounts (Cash less Credit, contacts' accounts of those types included).
    cash: Decimal = Money
    # What is in all the envelopes together (short ones count below zero), with what Credit Dues holds above what is
    # owed (below zero: what it is short).
    in_envelopes: Decimal = Money
    # cash - in_envelopes: money not in any envelope yet. Below zero: more was put in envelopes than there is.
    unallocated: Decimal = Money
    # What the short envelopes are below zero, together (a positive figure).
    short_total: Decimal = Money
    # finode's own Credit Dues: money kept for what is owed on Credit accounts. Entries fill and empty it by
    # themselves; the person may move money out (it goes short) and cover it (2026-12-23). Unallocated, the envelopes
    # and what is owed together are what the Cash accounts hold. Empty: no Credit account and nothing in it.
    credit: EnvelopeRead | None = None
    # The first day anything was put in an envelope; spending before it is in none. Empty: never.
    started: Date | None = None
    envelopes: list[EnvelopeRead]
    # Entries since budgeting started whose money left the budget and is not (all) split across envelopes yet, and
    # how much of it waits.
    to_file: int = 0
    to_file_total: Decimal = Money
    # Those entries' ids (the To sort count joins them with the uncategorised ones).
    to_file_ids: list[UUID] = Field(default_factory=list, exclude=True)


class EnvelopeLine(BaseModel):
    """A line of an envelope's register, with what was in the envelope after it."""

    date: Date
    kind: Literal["fill", "take_back", "move_in", "move_out", "spend", "refund", "reserved", "repaid"]
    # Signed: what it did to the envelope.
    amount: Decimal = Money
    balance: Decimal = Money
    # A fill or a move: its id (to edit or delete it) and the other envelope (empty: Unallocated).
    move_id: UUID | None = None
    other_envelope_id: UUID | None = None
    other_name: str | None = None
    note: str | None = None
    # What an entry did (Credit Dues' lines too: reserved, repaid): the entry, and its payee.
    transaction_id: UUID | None = None
    payee: str | None = None


class EnvelopeDetailRead(BaseModel):
    envelope: EnvelopeRead
    currency: str
    # finode's own (Credit Dues): entries fill and empty it; the person may move money in and out, never rename,
    # close, merge or delete it.
    system: bool = False
    # Newest first.
    lines: list[EnvelopeLine]


class EnvelopeMoveCreate(BaseModel):
    """Put money in an envelope (from empty: Unallocated), move it between two, or take it back (to empty)."""

    date: Day | None = None
    from_envelope_id: UUID | None = None
    to_envelope_id: UUID | None = None
    amount: Decimal = Amount
    note: str | None = Field(default=None, max_length=200)
    # Taking out more than an envelope holds makes it short: only when the person says so.
    allow_short: bool = False


class EnvelopeMoveRead(BaseModel):
    id: UUID
    date: Date
    from_envelope_id: UUID | None
    to_envelope_id: UUID | None
    amount: Decimal = Money
    note: str | None = None


class EnvelopeFillMany(BaseModel):
    """Fill several envelopes at once from Unallocated (the Fill envelopes sheet): one move per envelope."""

    date: Day | None = None
    fills: dict[UUID, Decimal]


class EnvelopeCreate(BaseModel):
    name: str = Field(max_length=40)
    details: str | None = Field(default=None, max_length=200)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        from .account import clean_name  # here: schemas/account.py imports this module through schemas/transaction.py

        return clean_name(value)


class EnvelopeUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=40)
    details: str | None = Field(default=None, max_length=200)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        from .account import clean_name  # here: schemas/account.py imports this module through schemas/transaction.py

        return None if value is None else clean_name(value)


class EnvelopeInfo(BaseModel):
    """An envelope's own fields (its form), without its balance."""

    id: UUID
    name: str
    details: str | None = None
    closed: bool = False


class EnvelopeDeleteResult(BaseModel):
    # deleted: it was never used; closed: it has history, so it was closed instead.
    outcome: Literal["deleted", "closed"]
    envelope: EnvelopeInfo


class EnvelopeMergeResult(BaseModel):
    """What merging one envelope into another did (or, for a dry run, would do)."""

    dry_run: bool
    merged: bool
    source: str
    into: str
    # What the merged envelope holds today, what the other holds, and what the other holds with both.
    balance_moved: Decimal = Money
    into_balance: Decimal = Money
    balance_after: Decimal = Money
    # Entries split across the merged envelope, and its fills and moves, that become the other's. Moves between the
    # two cancel out and go.
    entries_moved: int
    fills_moved: int
    moves_dropped: int


class EnvelopePart(BaseModel):
    """Part of an entry's money that crossed the budget's edge, from (or back into) one envelope."""

    envelope_id: UUID
    amount: Decimal = Amount


class EnvelopePartRead(BaseModel):
    envelope_id: UUID
    name: str
    amount: Decimal = Money
    # What the envelope holds today, below zero when it is short.
    balance: Decimal = Money


class EnvelopeSplitWrite(BaseModel):
    """An entry's whole envelope split ([] takes it off)."""

    parts: list[EnvelopePart]


class EnvelopeSplitRead(BaseModel):
    """How an entry's money that crossed the budget's edge is split across envelopes."""

    transaction_id: UUID
    # out: money left the budget (spent from envelopes); in: it came in (Unallocated unless envelopes are named);
    # none: nothing crossed, so no envelope takes part.
    direction: Literal["out", "in", "none"]
    # What crossed the edge (a positive figure), what the parts hold, and what is left in no envelope.
    flow: Decimal = Money
    split: Decimal = Money
    left: Decimal = Money
    parts: list[EnvelopePartRead]
    # What finode's own Credit Dues paid when nothing crossed the edge: a card's bill paid from the bank. Zero otherwise.
    dues: Decimal = Money
