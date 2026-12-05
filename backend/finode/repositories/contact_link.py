"""Persistence for contacts who use finode: invites, links and blocks.

What the owner keeps is filtered by their id like everything else. These reach past it, on purpose and nowhere else:
- finding an invite by its token's hash (`invite_by_token`: holding the token is the invitee's proof);
- the name the inviter gave themselves in their profile (`inviter_name`, shown on the invite);
- whether either person blocked the other (`blocked` with the other's id);
- the other side of a link by its `link_id` (`peers`, `end`: a link holds only while both sides are there);
- the inviter's side when an invite is accepted (`side`, `drop_orphans` and `add_link` with the inviter's id);
- shared bills sent to the owner (`incoming`, `proposal_to_me`, `decide`): the sender's row, addressed to the owner;
- the pending bills of a link when it ends (`drop_proposals`).
Each reads or writes only invites, links, blocks and proposals, never anything in the other person's books."""

import builtins
from datetime import datetime
from uuid import UUID

from sqlmodel import Session, col, select

from ..models.contact import Contact
from ..models.contact_link import ContactBlock, ContactInvite, ContactLink, ContactProposal
from ..models.profile import Profile
from ..models.utils import utc_now


class LinkRepository:
    def __init__(self, db: Session, uid: UUID):
        self.db = db
        self.uid = uid

    # ---- invites -----------------------------------------------------------------------------------

    def add_invite(self, contact_id: UUID, token_hash: str, expires_at: datetime) -> ContactInvite:
        row = ContactInvite(user_id=self.uid, contact_id=contact_id, token_hash=token_hash, expires_at=expires_at)
        self.db.add(row)
        self.db.flush()
        return row

    def invites(self, contact_id: UUID | None = None) -> builtins.list[ContactInvite]:
        statement = select(ContactInvite).where(ContactInvite.user_id == self.uid)
        if contact_id is not None:
            statement = statement.where(ContactInvite.contact_id == contact_id)
        return list(self.db.exec(statement).all())

    def invite_by_token(self, token_hash: str) -> ContactInvite | None:
        """Anyone's invite, found by its token's hash: holding the token is what lets the invitee see it."""
        return self.db.exec(select(ContactInvite).where(ContactInvite.token_hash == token_hash)).first()

    def delete(self, row: ContactInvite) -> None:
        self.db.delete(row)
        self.db.flush()

    def inviter_name(self, user_id: UUID) -> str | None:
        """The name the inviter gave themselves in their profile, shown on their invite."""
        profile = self.db.get(Profile, user_id)
        if profile is None or not profile.first_name:
            return None
        return " ".join(p for p in (profile.first_name, profile.last_name) if p)

    def standing(self, contact_id: UUID) -> builtins.list[tuple[datetime | None, datetime | None, UUID | None, bool]]:
        """In one query, for one of the owner's contacts: each invite's (created, expires_at), the contact's link id
        and whether a block was made from it (one row per invite, or one row with none)."""
        statement = (
            select(ContactInvite.created, ContactInvite.expires_at, ContactLink.link_id, ContactBlock.id)
            .select_from(Contact)
            .outerjoin(
                ContactInvite,
                (col(ContactInvite.contact_id) == Contact.id) & (col(ContactInvite.user_id) == self.uid),
            )
            .outerjoin(
                ContactLink, (col(ContactLink.contact_id) == Contact.id) & (col(ContactLink.user_id) == self.uid)
            )
            .outerjoin(
                ContactBlock, (col(ContactBlock.contact_id) == Contact.id) & (col(ContactBlock.user_id) == self.uid)
            )
            .where(Contact.id == contact_id, Contact.user_id == self.uid)
        )
        return [
            (created, expires, link_id, block_id is not None)
            for created, expires, link_id, block_id in self.db.exec(statement).all()
        ]

    # ---- links -------------------------------------------------------------------------------------

    def links(self) -> builtins.list[ContactLink]:
        """The owner's sides of their links (some may have lost their other side: see `peers`)."""
        return list(self.db.exec(select(ContactLink).where(ContactLink.user_id == self.uid)).all())

    def peers(self, link_ids: builtins.list[UUID]) -> set[UUID]:
        """Which of these links still have the other side: the peer's row with the same `link_id`."""
        if not link_ids:
            return set()
        statement = select(ContactLink.link_id).where(
            col(ContactLink.link_id).in_(link_ids), ContactLink.user_id != self.uid
        )
        return set(self.db.exec(statement).all())

    def add_link(self, user_id: UUID, contact_id: UUID, link_id: UUID, peer_user_id: UUID) -> ContactLink:
        """One side of a new link. The invitee's accept writes both sides: the inviter's, on the contact they invited
        from, is the one write into someone else's rows, and it holds only the link itself."""
        row = ContactLink(user_id=user_id, contact_id=contact_id, link_id=link_id, peer_user_id=peer_user_id)
        self.db.add(row)
        self.db.flush()
        return row

    def end(self, link_id: UUID) -> None:
        """Remove both sides of a link (either person may end it), and what is still waiting on it."""
        self.drop_proposals(link_id)
        for row in self.db.exec(select(ContactLink).where(ContactLink.link_id == link_id)).all():
            self.db.delete(row)
        self.db.flush()

    def drop_orphans(self, user_id: UUID, peer_user_id: UUID, contact_id: UUID | None) -> None:
        """Before a new link: a side whose other side is gone (the peer erased their data) is removed, so it does not
        hold the contact or the pair."""
        mine = select(ContactLink).where(ContactLink.user_id == user_id)
        if contact_id is None:
            rows = self.db.exec(mine.where(ContactLink.peer_user_id == peer_user_id)).all()
        else:
            rows = self.db.exec(
                mine.where((ContactLink.contact_id == contact_id) | (ContactLink.peer_user_id == peer_user_id))
            ).all()
        for row in rows:
            others = self.db.exec(
                select(ContactLink).where(ContactLink.link_id == row.link_id, ContactLink.user_id != user_id)
            ).first()
            if others is None:
                self.db.delete(row)
        self.db.flush()

    def side(
        self, user_id: UUID, contact_id: UUID | None = None, peer_user_id: UUID | None = None
    ) -> ContactLink | None:
        statement = select(ContactLink).where(ContactLink.user_id == user_id)
        if contact_id is not None:
            statement = statement.where(ContactLink.contact_id == contact_id)
        if peer_user_id is not None:
            statement = statement.where(ContactLink.peer_user_id == peer_user_id)
        return self.db.exec(statement).first()

    # ---- blocks ------------------------------------------------------------------------------------

    def block(self, blocked_user_id: UUID, contact_id: UUID) -> None:
        found = self._block(self.uid, blocked_user_id)
        if found is None:
            self.db.add(ContactBlock(user_id=self.uid, blocked_user_id=blocked_user_id, contact_id=contact_id))
        else:
            found.contact_id = contact_id
            self.db.add(found)
        self.db.flush()

    def blocked(self, user_id: UUID, blocked_user_id: UUID) -> bool:
        return self._block(user_id, blocked_user_id) is not None

    def block_on(self, contact_id: UUID) -> ContactBlock | None:
        """The owner's block made from this contact, if any."""
        statement = select(ContactBlock).where(ContactBlock.user_id == self.uid, ContactBlock.contact_id == contact_id)
        return self.db.exec(statement).first()

    def blocks(self) -> builtins.list[ContactBlock]:
        return list(self.db.exec(select(ContactBlock).where(ContactBlock.user_id == self.uid)).all())

    def unblock(self, row: ContactBlock) -> None:
        self.db.delete(row)
        self.db.flush()

    def forget_contact(self, contact_id: UUID) -> None:
        """Before the owner's contact is deleted: its invites go, its link ends for both, and a block made from it
        stays without it."""
        for invite in self.invites(contact_id):
            self.db.delete(invite)
        side = self.side(self.uid, contact_id=contact_id)
        if side is not None:
            self.end(side.link_id)
        block = self.block_on(contact_id)
        if block is not None:
            block.contact_id = None
            self.db.add(block)
        self.db.flush()

    def _block(self, user_id: UUID, blocked_user_id: UUID) -> ContactBlock | None:
        statement = select(ContactBlock).where(
            ContactBlock.user_id == user_id, ContactBlock.blocked_user_id == blocked_user_id
        )
        return self.db.exec(statement).first()

    # ---- proposals ---------------------------------------------------------------------------------

    def add_proposal(self, row: ContactProposal) -> ContactProposal:
        self.db.add(row)
        self.db.flush()
        return row

    def sent(self) -> builtins.list[ContactProposal]:
        """The owner's own sent proposals (for the day's cap and what has been sent)."""
        return list(self.db.exec(select(ContactProposal).where(ContactProposal.user_id == self.uid)).all())

    def sent_from(self, transaction_ids: builtins.list[UUID]) -> set[UUID]:
        """Which of the owner's entries were sent already."""
        if not transaction_ids:
            return set()
        statement = select(ContactProposal.transaction_id).where(
            ContactProposal.user_id == self.uid, col(ContactProposal.transaction_id).in_(transaction_ids)
        )
        return set(self.db.exec(statement).all())

    def withdraw(self, transaction_id: UUID) -> None:
        """The owner's bill changed or went: what was sent from it goes too (and may be sent again once changed)."""
        statement = select(ContactProposal).where(
            ContactProposal.user_id == self.uid, ContactProposal.transaction_id == transaction_id
        )
        for row in self.db.exec(statement).all():
            self.db.delete(row)
        self.db.flush()

    def incoming(self) -> builtins.list[ContactProposal]:
        """Bills sent to the owner and not yet answered, oldest first (whether their link still holds is the
        service's to check)."""
        statement = (
            select(ContactProposal)
            .where(ContactProposal.to_user_id == self.uid, ContactProposal.status == "pending")
            .order_by(col(ContactProposal.created))
        )
        return list(self.db.exec(statement).all())

    def proposal_to_me(self, proposal_id: UUID, lock: bool = False) -> ContactProposal | None:
        """A bill sent to the owner; `lock` holds it until the answer is committed, so two answers cannot both land."""
        statement = select(ContactProposal).where(
            ContactProposal.id == proposal_id, ContactProposal.to_user_id == self.uid
        )
        if lock:
            statement = statement.with_for_update()
        return self.db.exec(statement).first()

    def decide(self, row: ContactProposal, status: str) -> None:
        """The receiver's answer: the one change they make to the sender's row."""
        row.status = status
        row.decided_at = utc_now()
        self.db.add(row)
        self.db.flush()

    def drop_proposals(self, link_id: UUID) -> None:
        """When a link ends, what is still waiting on it goes (both ways)."""
        statement = select(ContactProposal).where(
            ContactProposal.link_id == link_id, ContactProposal.status == "pending"
        )
        for row in self.db.exec(statement).all():
            self.db.delete(row)
        self.db.flush()
