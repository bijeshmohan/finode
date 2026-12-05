"""Contacts who use finode: an invite to link a contact with the person themselves, what the invite shows the person
who opens it, and how one of your contacts stands (invited, linked, blocked)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from .contact import MAX_NAME, clean_contact_name

LinkState = Literal["none", "invited", "linked", "blocked"]


class InviteRead(BaseModel):
    """A new invite. `token` is shown this once (only its hash is kept): `path` is the address to send, on the app's
    own address."""

    token: str
    path: str
    expires_at: datetime


class LinkStatus(BaseModel):
    # none: not linked; invited: an invite is open (it may have been declined, which looks the same); linked: they
    # accepted; blocked: you unlinked and blocked them.
    state: LinkState
    # When the open invite runs out (invited only).
    expires_at: datetime | None = None


class InvitePerson(BaseModel):
    id: UUID
    name: str


class InviteView(BaseModel):
    """What an invite shows the person who opens it: who sent it (the name they gave in their profile), until when it
    holds, and their own contacts it could be linked with (those not linked already)."""

    inviter_name: str
    expires_at: datetime
    people: list[InvitePerson]


class InviteAccept(BaseModel):
    """Which of your contacts the inviter is: one you have (`contact_id`) or a new one by `name`. Exactly one."""

    contact_id: UUID | None = None
    name: str | None = Field(default=None, max_length=MAX_NAME)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        return None if value is None else clean_contact_name(value)

    @model_validator(mode="after")
    def _one(self) -> InviteAccept:
        if (self.contact_id is None) == (self.name is None):
            raise ValueError("name one of your contacts or a new name, not both")
        return self


class Unlink(BaseModel):
    # Also block them: they cannot link with you again until you lift it.
    block: bool = False
