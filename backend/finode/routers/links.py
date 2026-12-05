"""JSON API for contacts who use finode: invites to link a contact with the person themselves, accepting or declining
one, unlinking and blocking. The token of an invite travels in the body, never in an address, so it stays out of logs."""

from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from ..auth.identity import require_authenticated_user
from ..dependencies import Links
from ..schemas.contact_link import InviteAccept, InviteRead, InviteView, LinkStatus, Unlink
from .contact_utils import refused

router = APIRouter(tags=["contacts"], dependencies=[Depends(require_authenticated_user)])


class InviteToken(BaseModel):
    token: str = Field(max_length=100)


class InviteAnswer(InviteAccept):
    token: str = Field(max_length=100)


@router.get("/contacts/{contact_id}/link", response_model=LinkStatus)
def link_status(contact_id: UUID, links: Links):
    """How the contact stands: `none`, `invited` (an open invite, until `expires_at`; a declined one looks the same),
    `linked` or `blocked`."""
    try:
        links.contacts.get(contact_id)
        return links.status(contact_id)
    except ValueError as e:
        raise refused(e) from None


@router.post("/contacts/{contact_id}/invite", response_model=InviteRead, status_code=201)
def invite_contact(contact_id: UUID, links: Links):
    """A one-time invite to link the contact with the person themselves, to send them yourself (finode sends
    nothing). Its `path` on the app's address opens it; `token` is shown only now. It replaces the contact's open
    invite, holds for `FINODE_INVITE_DAYS` days, and needs your first name in Settings (the invite shows it). At most
    `FINODE_MAX_INVITES_PER_DAY` a day; refused for a contact linked or blocked already (409)."""
    try:
        return links.invite(contact_id)
    except ValueError as e:
        raise refused(e) from None


@router.delete("/contacts/{contact_id}/invite", status_code=204)
def cancel_invite(contact_id: UUID, links: Links):
    """Stop the contact's open invite from opening."""
    try:
        links.cancel_invite(contact_id)
    except ValueError as e:
        raise refused(e) from None
    return Response(status_code=204)


@router.post("/contacts/{contact_id}/unlink", response_model=LinkStatus)
def unlink_contact(contact_id: UUID, data: Unlink, links: Links):
    """End the link for both people; the contact and everything done with them stay. `block` keeps the two from
    linking again, and their invites from opening for you, until you lift it."""
    try:
        return links.unlink(contact_id, data.block)
    except ValueError as e:
        raise refused(e) from None


@router.post("/contacts/{contact_id}/unblock", response_model=LinkStatus)
def unblock_contact(contact_id: UUID, links: Links):
    """Lift a block made from this contact."""
    try:
        return links.unblock(contact_id)
    except ValueError as e:
        raise refused(e) from None


@router.post("/invites/open", response_model=InviteView)
def open_invite(data: InviteToken, links: Links):
    """What an invite shows the person who opens it: who sent it, until when, and their own contacts it could be
    linked with. 404, the same for every reason, for one that is unknown, used, run out, declined or blocked."""
    try:
        return links.show(data.token)
    except ValueError as e:
        raise refused(e) from None


@router.post("/invites/accept", response_model=LinkStatus)
def accept_invite(data: InviteAnswer, links: Links):
    """Link the sender with one of your contacts (`contact_id`) or a new one (`name`). Nothing in either person's books
    changes."""
    try:
        return links.accept(data.token, data)
    except ValueError as e:
        raise refused(e) from None


@router.post("/invites/decline", status_code=204)
def decline_invite(data: InviteToken, links: Links):
    """Say no, quietly: the invite stops opening, and its sender sees it run out as usual."""
    try:
        links.decline(data.token)
    except ValueError as e:
        raise refused(e) from None
    return Response(status_code=204)
