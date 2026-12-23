"""The change feed as the phone apps read it."""

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel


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
    # The keys of the rows deleted, by table (a tag on an entry: the entry's id, ":" and the tag's).
    deleted: dict[str, list[str]]
    # On the last page only.
    totals: SyncTotals | None
