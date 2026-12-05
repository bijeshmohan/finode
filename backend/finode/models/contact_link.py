"""Contacts who use finode: an invite to link one of your contacts with the person themselves, the link once they
accept (a row on each side), and the people you blocked. A contact stays the owner's own private record; a link only
says that two contacts, one in each person's books, are the same two people. Nobody writes into another's ledger."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Index, UniqueConstraint
from sqlmodel import Field, SQLModel

from .utils import utc_now


class ContactInvite(SQLModel, table=True):
    """An invite to link `contact_id` with the person it stands for. Only the hash of its token is kept: the token
    itself is shown once, in the link the owner sends. It lasts until `expires_at`, is used once, and a declined one
    looks the same to its sender as one nobody opened."""

    __tablename__ = "contact_invites"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_contact_invites_token"),
        Index("ix_contact_invites_user", "user_id"),
        Index("ix_contact_invites_contact", "contact_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="auth.users.id")
    contact_id: UUID = Field(foreign_key="contacts.id")
    token_hash: str = Field(max_length=64)
    created: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    declined_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class ContactLink(SQLModel, table=True):
    """One side of a link: the owner's contact is the person `peer_user_id`. The other side is the row with the same
    `link_id` in the peer's books. A link holds only while both rows are there: erasing either person's data, or
    unlinking, ends it for both."""

    __tablename__ = "contact_links"
    __table_args__ = (
        UniqueConstraint("contact_id", name="uq_contact_links_contact"),
        UniqueConstraint("user_id", "peer_user_id", name="uq_contact_links_pair"),
        Index("ix_contact_links_link", "link_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="auth.users.id")
    contact_id: UUID = Field(foreign_key="contacts.id")
    link_id: UUID
    peer_user_id: UUID
    created: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))


class ContactBlock(SQLModel, table=True):
    """Someone the owner unlinked and blocked: their invites no longer open for the owner, and nobody can link the two
    again until it is lifted. `contact_id` is the contact it was blocked from, so its page can show it and lift it;
    it is cleared when that contact is deleted (the block stays)."""

    __tablename__ = "contact_blocks"
    __table_args__ = (UniqueConstraint("user_id", "blocked_user_id", name="uq_contact_blocks_pair"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="auth.users.id", index=True)
    blocked_user_id: UUID
    contact_id: UUID | None = Field(default=None, foreign_key="contacts.id")
    created: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))
