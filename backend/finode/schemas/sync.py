"""The change feed as the phone apps read it, and the changes they send."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, field_validator

from .account import AccountCreate, AccountUpdate
from .category import CategoryCreate, CategoryPart, CategoryUpdate
from .contact import (
    ContactNew,
    ContactUpdate,
    ForgiveCreate,
    OpeningBalanceCreate,
    OpeningBalanceUpdate,
    SettlementCreate,
)
from .day import Day
from .entry import EntryForm
from .envelope import EnvelopeCreate, EnvelopeMoveCreate, EnvelopePart, EnvelopeUpdate
from .profile import ProfileUpdate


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
    """Record a new entry, under the id the phone gave it: an ordinary one, money to or from a contact, or a bill or an
    income shared with contacts."""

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
    """Delete an entry, or undo what was done with a contact."""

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


class AddAccount(BaseModel):
    """Add an account, under the id the phone gave it. What it holds is recorded on `date`, as the entry `entry_id`,
    against Opening Balances: `opening_id` is what a phone calls that account when it has not seen it yet."""

    do: Literal["add_account"]
    id: UUID
    date: Day
    entry_id: UUID
    opening_id: UUID | None = None
    account: AccountCreate


class ChangeAccount(BaseModel):
    """Change what `change` names of an account. A `balance` is what it held on `date`; the difference is recorded that
    day, as the entry `entry_id` (`opening_id`: see `AddAccount`)."""

    do: Literal["change_account"]
    id: UUID
    date: Day
    entry_id: UUID
    opening_id: UUID | None = None
    change: AccountUpdate


class CloseAccount(BaseModel):
    do: Literal["close_account"]
    id: UUID
    date: Day


class ReopenAccount(BaseModel):
    do: Literal["reopen_account"]
    id: UUID


class DeleteAccount(BaseModel):
    do: Literal["delete_account"]
    id: UUID


class AddCategory(BaseModel):
    do: Literal["add_category"]
    id: UUID
    category: CategoryCreate


class ChangeCategory(BaseModel):
    do: Literal["change_category"]
    id: UUID
    change: CategoryUpdate
    # Back to its icon's own colour: a phone leaves out what is null.
    own_tint: bool = False


class RemoveCategory(BaseModel):
    """Delete an unused category, or close one with history, as of `date`."""

    do: Literal["remove_category"]
    id: UUID
    date: Day


class ReopenCategory(BaseModel):
    do: Literal["reopen_category"]
    id: UUID


class AddEnvelope(BaseModel):
    do: Literal["add_envelope"]
    id: UUID
    envelope: EnvelopeCreate


class ChangeEnvelope(BaseModel):
    do: Literal["change_envelope"]
    id: UUID
    change: EnvelopeUpdate


class RemoveEnvelope(BaseModel):
    """Delete an envelope nothing went through, or close one with history: what is in it goes back to Unallocated on
    `date`, as the move `move_id`."""

    do: Literal["remove_envelope"]
    id: UUID
    date: Day
    move_id: UUID


class MergeEnvelope(BaseModel):
    do: Literal["merge_envelope"]
    id: UUID
    into: UUID


class RenameTag(BaseModel):
    """Tags go by their names: one made on a phone has another id there. Naming another tag makes the two one."""

    do: Literal["rename_tag"]
    tag: str = Field(max_length=100)
    name: str = Field(max_length=100)


class DeleteTag(BaseModel):
    do: Literal["delete_tag"]
    tag: str = Field(max_length=100)


class AddContact(BaseModel):
    """Add a person, under the id the phone gave them. What they already owed is an `open_balance` after it."""

    do: Literal["add_contact"]
    id: UUID
    contact: ContactNew


class ChangeContact(BaseModel):
    """Change what `change` names of a person; an empty email, phone or note clears it."""

    do: Literal["change_contact"]
    id: UUID
    change: ContactUpdate


class ArchiveContact(BaseModel):
    do: Literal["archive_contact"]
    id: UUID


class RestoreContact(BaseModel):
    do: Literal["restore_contact"]
    id: UUID


class RemoveContact(BaseModel):
    """Delete a person nothing was ever done with, or archive one with history."""

    do: Literal["remove_contact"]
    id: UUID


class OpenBalance(BaseModel):
    """What a person already owed, or was owed, before finode: the entry `id` (`opening_id`: see `AddAccount`)."""

    do: Literal["open_balance"]
    id: UUID
    contact_id: UUID
    opening_id: UUID | None = None
    opening: OpeningBalanceCreate


class ChangeOpening(BaseModel):
    do: Literal["change_opening"]
    id: UUID
    based_on: int = Field(ge=0)
    change: OpeningBalanceUpdate


class Settle(BaseModel):
    """Pay back what is owed, or be paid back, oldest first: the entry `id`."""

    do: Literal["settle"]
    id: UUID
    contact_id: UUID
    settlement: SettlementCreate


class LetGo(BaseModel):
    """Forgive what is owed, either way: the entry `id`."""

    do: Literal["forgive"]
    id: UUID
    contact_id: UUID
    forgive: ForgiveCreate


class ChangeSettings(BaseModel):
    """Change the name, the currency or the order of the account types: only what is given."""

    do: Literal["settings"]
    change: ProfileUpdate


Action = Annotated[
    Record
    | Change
    | Delete
    | SortCategories
    | SortEnvelopes
    | MoveMoney
    | AddAccount
    | ChangeAccount
    | CloseAccount
    | ReopenAccount
    | DeleteAccount
    | AddCategory
    | ChangeCategory
    | RemoveCategory
    | ReopenCategory
    | AddEnvelope
    | ChangeEnvelope
    | RemoveEnvelope
    | MergeEnvelope
    | RenameTag
    | DeleteTag
    | AddContact
    | ChangeContact
    | ArchiveContact
    | RestoreContact
    | RemoveContact
    | OpenBalance
    | ChangeOpening
    | Settle
    | LetGo
    | ChangeSettings,
    Field(discriminator="do"),
]


# What an app from before 2026-12-27 calls the actions on a contact, then called a person. Take these out, with
# `as_called_now`, once no such app is in use.
OLD_ACTIONS = {f"{do}_person": f"{do}_contact" for do in ("add", "change", "archive", "restore", "remove")}


def as_called_now(action: dict[str, Any]) -> dict[str, Any]:
    """An action in the words of an app from before the rename, in today's: what waits on a phone is sent as it was
    written down, and is refused for good if it cannot be read."""
    action = dict(action)
    if isinstance(do := action.get("do"), str):
        action["do"] = OLD_ACTIONS.get(do, do)
    for old, new in (("person", "contact"), ("person_id", "contact_id")):
        if old in action:
            action.setdefault(new, action.pop(old))
    form = action.get("form")
    share = form.get("share") if isinstance(form, dict) else None
    if isinstance(form, dict) and isinstance(share, dict) and "people" in share:
        share = dict(share)
        share.setdefault("contacts", share.pop("people"))
        action["form"] = {**form, "share": share}
    return action


class SyncSend(BaseModel):
    """One change the person made on the phone."""

    # The run of revisions the phone's copy is of.
    epoch: str = Field(max_length=32)
    # The phone's own name for this change: sent again with the same one, it is made once.
    key: str = Field(min_length=8, max_length=100)
    action: Action
    # When the person made it, by the phone's clock. An app from before 2026-12-28 leaves it out, and asks them instead
    # when an entry was changed in two places (`clash`, `gone`).
    made: AwareDatetime | None = None

    @field_validator("action", mode="before")
    @classmethod
    def _older_words(cls, action: Any) -> Any:
        return as_called_now(action) if isinstance(action, dict) else action


class SyncSent(BaseModel):
    """What became of it. Only `done` changed anything.

    - `done`: made, now or when it was first sent; `revision` is what a later change to the same entry is based on.
      Without a `revision` something later stands in its place, and nothing was changed: the phone lets go of it.
    - `refused`: the rules say no, and `reason` is for the person to read. Sending it again as it is will not help.
    - `clash`: the entry was changed somewhere else after the revision this was based on. The person picks.
      Only without `made`.
    - `gone`: what it changes (an entry, an account…) was deleted or merged away somewhere else. Only without `made`.
    - `reset`: the books were erased since: download them again."""

    status: Literal["done", "refused", "clash", "gone", "reset"]
    revision: int | None = None
    # With `done`, when it was made just now: the revision before it. Everything after that up to `revision` is this
    # change, so what the person did next, looking at the books as of `before` or later, is based on `revision`.
    before: int | None = None
    reason: str | None = None
