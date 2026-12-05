"""Contacts who use finode: linking one of your contacts with the person themselves.

A contact stays the owner's own private record; a link only says that two contacts, one in each person's books, are
the same two people, and nothing in either ledger changes when it is made or ends. It is made only by invite and
accept: the owner makes a one-time invite from a contact and sends its address themselves (finode sends nothing and
never says whether a phone number or an email is on finode), and the person who opens it picks which of their own
contacts the inviter is, or makes one. Declining is quiet: the inviter's invite just runs out. Either person may
unlink, and blocking stops the other's invites from opening and any new link between the two, until it is lifted.

A link is a row on each side with the same `link_id`, and holds only while both are there: erasing one person's data
removes their side and ends it for both, with no row pointing into books that are gone."""

import builtins
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from ..config import settings
from ..limits import LimitReached
from ..models.contact_link import ContactInvite
from ..models.utils import utc_now
from ..repositories.contact_link import LinkRepository
from ..schemas.contact import ContactCreate
from ..schemas.contact_link import InviteAccept, InvitePerson, InviteRead, InviteView, LinkStatus
from .contact import ContactService
from .contact_errors import ConflictError, NotFoundError

INVITE_PATH = "/invite/"


class InviteNotFoundError(NotFoundError):
    """One message for every invite that cannot be opened (unknown, run out, used, declined, blocked): the answer
    tells nobody which."""

    def __init__(self) -> None:
        super().__init__("this invite is not valid any more: ask for a new one!")


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)  # SQLite drops the zone


class LinkService:
    def __init__(self, contacts: ContactService, lr: LinkRepository | None = None):
        self.contacts = contacts
        self.db = contacts.db
        self.uid = contacts.ar.uid
        self.lr = lr or LinkRepository(self.db, self.uid)

    # ---- reading -----------------------------------------------------------------------------------

    def status(self, contact_id: UUID) -> LinkStatus:
        """How one contact stands, in one query (two when it has a link: is the other side still there?)."""
        rows = self.lr.standing(contact_id)
        if any(blocked for *_, blocked in rows):
            return LinkStatus(state="blocked")
        link_id = next((link for _, _, link, _ in rows if link is not None), None)
        if link_id is not None and self.lr.peers([link_id]):
            return LinkStatus(state="linked")
        now = utc_now()
        live = [aware(expires) for _, expires, _, _ in rows if expires is not None and aware(expires) > now]
        if live:
            return LinkStatus(state="invited", expires_at=max(live))
        return LinkStatus(state="none")

    # ---- inviting ----------------------------------------------------------------------------------

    def invite(self, contact_id: UUID) -> InviteRead:
        """A new one-time invite from a contact, replacing an open one. Refused for a contact already linked or
        blocked, without a name of your own to show on it, and past the day's cap."""
        contact = self.contacts.active(contact_id)
        state = self.status(contact_id).state
        if state == "linked":
            raise ConflictError(f"'{contact.name}' is linked already!")
        if state == "blocked":
            raise ConflictError(f"you blocked '{contact.name}': lift the block first!")
        if self.lr.inviter_name(self.uid) is None:
            raise ValueError("add your name in Settings first, so the person you invite knows who it is from!")
        now = utc_now()
        invites = self.lr.invites()
        made_today = [i for i in invites if aware(i.created) > now - timedelta(days=1)]
        if settings.max_invites_per_day and len(made_today) >= settings.max_invites_per_day:
            raise LimitReached(f"you can make {settings.max_invites_per_day} invites a day: try again tomorrow!")
        for old in invites:
            if old.contact_id == contact_id and aware(old.expires_at) > now:
                old.expires_at = now  # replaced: it stops opening, and still counts toward today
                self.db.add(old)
            elif aware(old.expires_at) <= now and aware(old.created) <= now - timedelta(days=1):
                self.lr.delete(old)  # run out and no longer counted: nothing to keep
        token = secrets.token_urlsafe(32)
        expires_at = now + timedelta(days=settings.invite_days)
        self.lr.add_invite(contact_id, token_hash(token), expires_at)
        self.db.commit()
        return InviteRead(token=token, path=f"{INVITE_PATH}{token}", expires_at=expires_at)

    def cancel_invite(self, contact_id: UUID) -> None:
        """Stop the contact's open invite from opening."""
        self.contacts.get(contact_id)
        now = utc_now()
        for invite in self.lr.invites(contact_id):
            if aware(invite.expires_at) > now:
                invite.expires_at = now
                self.db.add(invite)
        self.db.commit()

    # ---- opening an invite -------------------------------------------------------------------------

    def _usable(self, token: str) -> tuple[ContactInvite, str]:
        """The invite behind a token, for someone other than its sender, with the sender's name. Every reason it
        cannot be used gives the same answer, so a token says nothing about who is on finode."""
        invite = self.lr.invite_by_token(token_hash(token)) if token else None
        if (
            invite is None
            or aware(invite.expires_at) <= utc_now()
            or invite.declined_at is not None
            or self.lr.blocked(self.uid, invite.user_id)
            or self.lr.blocked(invite.user_id, self.uid)
        ):
            raise InviteNotFoundError()
        if invite.user_id == self.uid:
            raise ValueError("this is your own invite: send it to the person you made it for!")
        name = self.lr.inviter_name(invite.user_id)
        if name is None:
            raise InviteNotFoundError()
        return invite, name

    def _free_people(self) -> builtins.list[InvitePerson]:
        taken = {s.contact_id for s in self.lr.links()} | {
            b.contact_id for b in self.lr.blocks() if b.contact_id is not None
        }
        return [
            InvitePerson(id=c.id, name=c.name)
            for c in self.contacts.people()
            if c.archived_at is None and c.id not in taken
        ]

    def show(self, token: str) -> InviteView:
        invite, name = self._usable(token)
        return InviteView(inviter_name=name, expires_at=aware(invite.expires_at), people=self._free_people())

    def accept(self, token: str, data: InviteAccept) -> LinkStatus:
        """Link the inviter with one of your contacts (or a new one), on both sides, and use the invite up."""
        invite, name = self._usable(token)
        inviter = invite.user_id
        self.lr.drop_orphans(self.uid, inviter, data.contact_id)
        self.lr.drop_orphans(inviter, self.uid, invite.contact_id)
        if self.lr.side(self.uid, peer_user_id=inviter) is not None:
            raise ConflictError(f"you are linked with {name} already!")
        if self.lr.side(inviter, contact_id=invite.contact_id) is not None:
            raise InviteNotFoundError()
        if data.contact_id is not None:
            contact = self.contacts.active(data.contact_id)
            if self.lr.side(self.uid, contact_id=contact.id) is not None:
                raise ConflictError(f"'{contact.name}' is linked with someone else already!")
            contact_id = contact.id
        else:
            contact_id = self.contacts.create(ContactCreate(name=data.name or name)).id
        try:
            link_id = uuid4()
            self.lr.add_link(self.uid, contact_id, link_id, inviter)
            self.lr.add_link(inviter, invite.contact_id, link_id, self.uid)
            self.lr.delete(invite)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return LinkStatus(state="linked")

    def decline(self, token: str) -> None:
        """Say no, quietly: the inviter sees their invite run out as usual, and it no longer opens."""
        invite, _ = self._usable(token)
        invite.declined_at = utc_now()
        self.db.add(invite)
        self.db.commit()

    # ---- ending a link -----------------------------------------------------------------------------

    def unlink(self, contact_id: UUID, block: bool = False) -> LinkStatus:
        """End the link for both people. The contact and everything done with them stay. `block` keeps the two from
        linking again until it is lifted."""
        contact = self.contacts.get(contact_id)
        side = self.lr.side(self.uid, contact_id=contact_id)
        if side is None or self.status(contact_id).state != "linked":
            raise ValueError(f"'{contact.name}' is not linked!")
        peer = side.peer_user_id
        self.lr.end(side.link_id)
        if block:
            self.lr.block(peer, contact_id)
        self.db.commit()
        return self.status(contact_id)

    def unblock(self, contact_id: UUID) -> LinkStatus:
        contact = self.contacts.get(contact_id)
        block = self.lr.block_on(contact_id)
        if block is None:
            raise ValueError(f"'{contact.name}' is not blocked!")
        self.lr.unblock(block)
        self.db.commit()
        return self.status(contact_id)
