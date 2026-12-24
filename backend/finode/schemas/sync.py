"""The change feed as the phone apps read it, and the changes they send."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from .category import CategoryPart
from .entry import EntryForm
from .envelope import EnvelopeMoveCreate, EnvelopePart


class SyncTotals(BaseModel):
    """What the phone's copy must come to once it has everything up to `revision`: a difference means it went wrong, and
    it downloads the books again."""

    # Debits less credits of every account with lines, entries dated ahead included.
    accounts: dict[UUID, Decimal]
    # What every envelope holds (finode's own included), moves dated ahead included.
    envelopes: dict[UUID, Decimal]


class SyncPage(BaseModel):
    # Names this run of revisions: sent back with `after`.
    epoch: str
    # What this page brings the phone to: the next page's `after`.
    revision: int
    # The phone's copy cannot be continued (it is of another epoch): empty it, this page is the first of a new one.
    reset: bool
    # More pages follow. Pages are applied together, in one go, once there are no more: only then do the books add up.
    more: bool
    # Today by finode's clock.
    today: date
    # The rows added or changed, by table, each with its own `revision`.
    rows: dict[str, list[dict[str, Any]]]
    # The keys of the rows deleted, by table: the id without hyphens, as the phones keep it (a tag on an entry: the
    # entry's id, ":" and the tag's).
    deleted: dict[str, list[str]]
    # On the last page only.
    totals: SyncTotals | None


class Record(BaseModel):
    """Record a new entry, under the id the phone gave it."""

    do: Literal["record"]
    id: UUID
    form: EntryForm


class Change(BaseModel):
    """Make an entry what the form now says."""

    do: Literal["change"]
    id: UUID
    based_on: int = Field(ge=0)
    form: EntryForm


class Delete(BaseModel):
    do: Literal["delete"]
    id: UUID
    based_on: int = Field(ge=0)


class SortCategories(BaseModel):
    """Split an entry across categories (`PUT /api/transactions/{transaction_id}/categories`)."""

    do: Literal["categories"]
    id: UUID
    based_on: int = Field(ge=0)
    parts: list[CategoryPart]


class SortEnvelopes(BaseModel):
    """Split an entry across envelopes (`PUT /api/envelopes/entries/{transaction_id}`)."""

    do: Literal["envelopes"]
    id: UUID
    based_on: int = Field(ge=0)
    parts: list[EnvelopePart]


class MoveMoney(BaseModel):
    """Fill an envelope, or move money between two, under the id the phone gave the move."""

    do: Literal["move"]
    id: UUID
    move: EnvelopeMoveCreate


Action = Annotated[
    Record | Change | Delete | SortCategories | SortEnvelopes | MoveMoney,
    Field(discriminator="do"),
]


class SyncSend(BaseModel):
    """One change the person made on the phone."""

    # The run of revisions the phone's copy is of.
    epoch: str = Field(max_length=32)
    # The phone's own name for this change: sent again with the same one, it is made once.
    key: str = Field(min_length=8, max_length=100)
    action: Action


class SyncSent(BaseModel):
    """What became of it. Only `done` changed anything.

    - `done`: made, now or when it was first sent; `revision` is what a later change to the same entry is based on.
    - `refused`: the rules say no, and `reason` is for the person to read. Sending it again as it is will not help.
    - `clash`: the entry was changed somewhere else after the revision this was based on. The person picks.
    - `gone`: the entry was deleted somewhere else.
    - `reset`: the books were erased since: download them again."""

    status: Literal["done", "refused", "clash", "gone", "reset"]
    revision: int | None = None
    reason: str | None = None
