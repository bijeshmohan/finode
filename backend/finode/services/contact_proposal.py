"""Shared bills between people who use finode: one sends a bill to a linked person, who accepts it into their own
books, with their own category and account, or declines it.

Nobody writes into another person's books. The sender sends a copy of what their bill says in the receiver's terms
(the bill, the receiver's share, what the receiver paid of it); accepting records it as the receiver's own shared
expense with their contact for the sender, through the same service as a bill they typed themselves, so their share
is spending and what is owed between the two is theirs to settle. Only linked people can send, a bill is sent once,
sending is capped per day, and declining is quiet: the sender's side reads "sent" whatever happens. A bill shared
between more than two people cannot be sent yet: who owes whom then depends on people the receiver may not know.

When the sender reverses or edits the entry, what was sent goes with it (`LinkRepository.withdraw`, from
`TransactionRepository.delete` and `ExpenseSharingService.detach`; an edited bill can be sent again); when the link
ends, what is still waiting on it goes (`LinkRepository.end`)."""

import builtins
from datetime import timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from ..config import settings
from ..limits import LimitReached
from ..models.contact_link import ContactProposal
from ..models.utils import utc_now
from ..schemas.contact_link import ProposalAccept, ProposalAccepted, ProposalRead, ProposalSent
from ..schemas.shared_expense import ContributionIn, ParticipantIn, PaymentIn, SharedExpenseCreate
from .contact_errors import ConflictError, NotFoundError
from .contact_link import LinkService, aware
from .expense_sharing import ExpenseSharingService

ZERO = Decimal(0)
SendState = Literal["can_send", "sent"]


class ProposalNotFoundError(NotFoundError):
    def __init__(self) -> None:
        super().__init__("this shared bill is not waiting for you any more!")


class ProposalService:
    def __init__(self, links: LinkService, expenses: ExpenseSharingService):
        self.links = links
        self.lr = links.lr
        self.expenses = expenses
        self.contacts = links.contacts
        self.db = links.db
        self.uid = links.uid

    # ---- sending -----------------------------------------------------------------------------------

    def _peer(self, contact_id: UUID) -> tuple[UUID, UUID] | None:
        """The link id and the other person, while the contact is linked."""
        side = self.lr.side(self.uid, contact_id=contact_id)
        if side is None or not self.lr.peers([side.link_id]):
            return None
        if self.lr.blocked(side.peer_user_id, self.uid) or self.lr.blocked(self.uid, side.peer_user_id):
            return None
        return side.link_id, side.peer_user_id

    def _two_person_bill(self, contact_id: UUID, transaction_id: UUID) -> tuple[Decimal, Decimal] | None:
        """For a confirmed bill shared between the owner and this contact alone: the contact's share and what they
        paid of it. None for anything else."""
        expense = self.expenses.er.by_transaction(transaction_id)
        if expense is None or expense.status != "confirmed":
            return None
        shares = self.expenses.er.shares_for([expense.id])[expense.id]
        if len(shares) != 2 or {s.contact_id for s in shares if not s.is_self} != {contact_id}:
            return None
        share = next(s.share_amount for s in shares if s.contact_id == contact_id)
        paid = self.expenses.er.contributions_for([expense.id])[expense.id]
        return share, sum((p.amount for p in paid if p.contact_id == contact_id), ZERO)

    def send_state(self, contact_id: UUID, transaction_id: UUID) -> SendState | None:
        """Whether an entry with a contact can be sent to them (`can_send`), was sent (`sent`), or neither."""
        if self.lr.sent_from([transaction_id]):
            return "sent"
        if self._peer(contact_id) is None or self._two_person_bill(contact_id, transaction_id) is None:
            return None
        return "can_send"

    def send(self, contact_id: UUID, transaction_id: UUID) -> ProposalSent:
        contact = self.contacts.active(contact_id)
        peer = self._peer(contact_id)
        if peer is None:
            raise ValueError(f"'{contact.name}' is not linked with you on finode: invite them first!")
        bill = self._two_person_bill(contact_id, transaction_id)
        expense = self.expenses.er.by_transaction(transaction_id)
        if bill is None or expense is None:
            raise ValueError(f"only a bill you shared with {contact.name} alone can be sent to them!")
        if self.lr.sent_from([transaction_id]):
            raise ConflictError(f"this bill was sent to {contact.name} already!")
        now = utc_now()
        today = [p for p in self.lr.sent() if aware(p.created) > now - timedelta(days=1)]
        if settings.max_proposals_per_day and len(today) >= settings.max_proposals_per_day:
            raise LimitReached(f"you can send {settings.max_proposals_per_day} bills a day: try again tomorrow!")
        share, paid = bill
        link_id, peer_user_id = peer
        row = self.lr.add_proposal(
            ContactProposal(
                user_id=self.uid,
                contact_id=contact_id,
                transaction_id=transaction_id,
                link_id=link_id,
                to_user_id=peer_user_id,
                description=expense.description,
                date=expense.date,
                total_amount=expense.total_amount,
                share=share,
                paid=paid,
            )
        )
        self.db.commit()
        return ProposalSent(id=row.id)

    # ---- receiving ---------------------------------------------------------------------------------

    def _mine(self) -> dict[UUID, UUID]:
        """My contact for each of my links that still holds, by the link."""
        sides = self.lr.links()
        live = self.lr.peers([s.link_id for s in sides])
        return {s.link_id: s.contact_id for s in sides if s.link_id in live}

    def incoming(self, contact_id: UUID | None = None) -> builtins.list[ProposalRead]:
        """Bills waiting for the owner's answer, oldest first (only those from someone `contact_id` stands for)."""
        rows = self.lr.incoming()
        if not rows:
            return []
        mine = self._mine()
        names = {c.id: c.name for c in self.contacts.cr.list()}
        senders: dict[UUID, str] = {}
        found = []
        for row in rows:
            mine_id = mine.get(row.link_id)
            if mine_id is None or (contact_id is not None and mine_id != contact_id):
                continue
            if row.user_id not in senders:
                senders[row.user_id] = self.lr.inviter_name(row.user_id) or names.get(mine_id, "")
            found.append(
                ProposalRead(
                    id=row.id,
                    from_name=senders[row.user_id],
                    contact_id=mine_id,
                    contact_name=names.get(mine_id, ""),
                    description=row.description,
                    date=row.date,
                    total_amount=row.total_amount,
                    share=row.share,
                    paid=row.paid,
                    owed=row.share - row.paid,
                )
            )
        return found

    def _waiting(self, proposal_id: UUID, lock: bool = False) -> tuple[ContactProposal, UUID]:
        row = self.lr.proposal_to_me(proposal_id, lock)
        contact_id = self._mine().get(row.link_id) if row is not None else None
        if row is None or row.status != "pending" or contact_id is None:
            raise ProposalNotFoundError()
        return row, contact_id

    def read(self, proposal_id: UUID) -> ProposalRead:
        row, contact_id = self._waiting(proposal_id)
        return next(p for p in self.incoming(contact_id) if p.id == row.id)

    def accept(self, data: ProposalAccept) -> ProposalAccepted:
        """Record the bill in the owner's own books as a bill shared with their contact for the sender: their share
        under their category, what they paid from their account, the rest paid by the sender."""
        row, contact_id = self._waiting(data.proposal_id, lock=True)
        if row.paid > 0 and data.account_id is None:
            raise ValueError("you paid part of this bill: choose the account you paid it from!")
        theirs = row.total_amount - row.share
        participants = [ParticipantIn(is_self=True, value=row.share)]
        participants.append(ParticipantIn(contact_id=contact_id, value=theirs))
        bill = SharedExpenseCreate(
            description=row.description,
            total_amount=row.total_amount,
            date=row.date,
            category_id=data.category_id,
            split_method="exact",
            participants=participants,
            payments=[PaymentIn(account_id=data.account_id, amount=row.paid)]
            if row.paid > 0 and data.account_id is not None
            else [],
            contributions=[ContributionIn(contact_id=contact_id, amount=row.total_amount - row.paid)]
            if row.total_amount > row.paid
            else [],
        )
        try:
            self.lr.decide(row, "accepted")
            made = self.expenses.create(bill, confirm=True)  # commits the answer with the entry
        except Exception:
            self.db.rollback()
            raise
        if made.transaction_id is None:  # confirmed above, so it has its entry
            raise ValueError("the bill could not be recorded!")
        return ProposalAccepted(transaction_id=made.transaction_id)

    def decline(self, proposal_id: UUID) -> None:
        """Say no, quietly: the sender is not told."""
        row, _ = self._waiting(proposal_id, lock=True)
        self.lr.decide(row, "declined")
        self.db.commit()
