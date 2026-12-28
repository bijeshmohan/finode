"""What the phone apps need to keep their own copy of the books in step (docs/developer/reference/sync.md): a revision
per person, and for every row they keep, the revision that last changed or deleted it.

Only the database's own triggers write those (models/sync_triggers.py), so no way of writing to the books, a bulk update
or a script included, can go around them. `receipts` is the other way round: what the phones have sent; `merges` is what
the server needs to read a change made on a phone before it heard of a merge, and `edits` to tell which of two changes to
one entry is the later."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, Index, false
from sqlmodel import Field, SQLModel

from .utils import utc_now


class SyncState(SQLModel, table=True):
    """`epoch` names a person's run of revisions, and a new one (the books were erased) tells every phone to start again.
    Writers lock this row, which puts their revisions in order."""

    __tablename__ = "sync_states"

    user_id: UUID = Field(primary_key=True, foreign_key="auth.users.id")
    epoch: str = Field(max_length=32)


class SyncChange(SQLModel, table=True):
    """The latest change to one row: there is one of these for each row, however often it changes. A deleted row keeps
    its own, so that a phone that still has the row hears of it."""

    __tablename__ = "sync_changes"
    __table_args__ = (Index("ix_sync_changes_user_revision", "user_id", "revision"),)

    user_id: UUID = Field(primary_key=True, foreign_key="auth.users.id")
    table_name: str = Field(primary_key=True, max_length=30)
    # The row's primary key: ids as 32 hexadecimal digits, joined by ":" when the key has two.
    row_key: str = Field(primary_key=True, max_length=65)
    revision: int = Field(sa_type=BigInteger)
    deleted: bool = Field(default=False, sa_column_kwargs={"server_default": false()})


class Receipt(SQLModel, table=True):
    """A change a phone sent and the server made, saved with it in one commit: the same key again answers with this and
    changes nothing. It outlives what it changed, so an entry deleted since is not recorded a second time."""

    __tablename__ = "receipts"

    user_id: UUID = Field(primary_key=True, foreign_key="auth.users.id")
    # The phone's own name for the change.
    key: str = Field(primary_key=True, max_length=100)
    # The latest revision once it was made: what the phone's next change to the same entry is based on.
    revision: int = Field(sa_type=BigInteger)
    created: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))


class Merge(SQLModel, table=True):
    """Where an account, a category or an envelope went when it was merged into another: a change a phone made before it
    heard of the merge still names the one that is gone. `into_id` is where it is now: when that one is merged too, the
    row is moved on with it."""

    __tablename__ = "merges"

    # What was merged away, by the id it had.
    id: UUID = Field(primary_key=True)
    user_id: UUID = Field(foreign_key="auth.users.id", index=True)
    into_id: UUID


class Edit(SQLModel, table=True):
    """When the person last changed or deleted an entry, on whichever device: a change a phone made earlier than that,
    and sends later, does not take its place. What finode does to an entry by itself (a merge, a renamed tag) is no
    edit. An entry that is as it was recorded has none; a deleted one keeps its own."""

    __tablename__ = "edits"

    transaction_id: UUID = Field(primary_key=True)
    user_id: UUID = Field(foreign_key="auth.users.id", index=True)
    made: datetime = Field(sa_type=DateTime(timezone=True))
    deleted: bool = Field(default=False, sa_column_kwargs={"server_default": false()})
