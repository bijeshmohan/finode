"""What the phone apps need to keep their own copy of the books in step (docs/developer/reference/sync.md): a revision
per person, and for every row they keep, the revision that last changed or deleted it.

Only the database's own triggers write here (models/sync_triggers.py), so no way of writing to the books, a bulk update
or a script included, can go around them."""

from uuid import UUID

from sqlalchemy import BigInteger, Index, false
from sqlmodel import Field, SQLModel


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
