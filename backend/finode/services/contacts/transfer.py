"""Money moving between the owner and a contact: loans, borrowings, advances and gifts.

Every transfer is one ordinary ledger entry made through the transaction service, together with what the contact
services keep about it (the activity row, the obligation it leaves, the idempotency key), saved in one commit.

- sent loan or advance: debit Assets:Cash:Contacts:X, credit your account; X owes you (a receivable).
- received borrowing or advance: debit your account, credit Liabilities:Credit:Contacts:X; you owe X (a payable).
- gift: spending (sent) or income (received) under a category; nothing is owed.
Nothing here is an expense or income at its principal value, so the budget only moves by the money in the accounts.

A loan or borrowing may be kept outside the budget (`outside`: X's Outside accounts), like a Reserve or a Loan: money
that comes from or goes into a Cash or Credit account then crosses the budget's edge, which is a
transfer and needs no category (2026-12-19); from or into a Reserve or a Loan the budget never sees it."""

import builtins
from decimal import Decimal
from uuid import UUID

from ...models.contact import Dealing
from ...models.transaction import PostingSide
from ...repositories.obligation import ObligationRepository
from ...schemas.contact import (
    OpeningBalanceCreate,
    OpeningBalanceUpdate,
    SettlementCreate,
    TransferCreate,
    TransferRead,
)
from ...schemas.envelope import EnvelopePart
from ...schemas.transaction import PostingCreate, TransactionCreate, TransactionRead, TransactionUpdate
from ..ledger.transaction import TransactionService
from .contact import PAYABLE, RECEIVABLE, ContactService, role
from .contact_errors import (
    ConflictError,
    DuplicateRequestError,
    InsufficientOutstandingBalanceError,
    InvalidTransferPurposeError,
    ReversalBlockedError,
)
from .settlement import SettlementService

TRANSFER_PURPOSES = ("loan", "borrowing", "advance", "gift", "opening")
ALLOWED = {
    "sent": ("loan", "advance", "gift"),
    "received": ("borrowing", "advance", "gift"),
}


class TransferService:
    def __init__(
        self,
        contacts: ContactService,
        transactions: TransactionService,
        ob: ObligationRepository,
        settlements: SettlementService,
    ):
        self.contacts = contacts
        self.accounts = contacts.accounts
        self.transactions = transactions  # made with contacts=True: it may post to a contact's accounts
        self.ob = ob
        self.db = ob.db
        self.settlements = settlements
        self.netting = settlements.netting

    # ---- shared with the other contact services ----------------------------------------------------

    def remember(self, key: str | None, transaction_id: UUID) -> None:
        if key:
            self.ob.add_request(key, transaction_id)

    # ---- recording ---------------------------------------------------------------------------------

    def _postings(self, contact_id: UUID, data: TransferCreate, account_id: UUID) -> builtins.list[PostingCreate]:
        ids = self.contacts.account_ids(contact_id)
        amount = data.amount
        sent = data.direction == "sent"
        mine = PostingCreate(
            account_id=account_id, side=PostingSide.CREDIT if sent else PostingSide.DEBIT, amount=amount
        )
        if data.purpose == "gift":
            roots = self.accounts.ar.root_ids()
            other = PostingCreate(
                account_id=roots["Expenses" if sent else "Income"],
                side=PostingSide.DEBIT if sent else PostingSide.CREDIT,
                amount=amount,
                category_id=data.category_id,
            )
        elif sent:
            other = PostingCreate(
                account_id=ids[role(RECEIVABLE, data.outside)],
                side=PostingSide.DEBIT,
                amount=amount,
                category_id=data.category_id,
            )
        else:
            other = PostingCreate(
                account_id=ids[role(PAYABLE, data.outside)],
                side=PostingSide.CREDIT,
                amount=amount,
                category_id=data.category_id,
            )
        return [other, mine] if sent else [mine, other]

    def record(
        self,
        contact_id: UUID,
        data: TransferCreate,
        key: str | None = None,
        transaction_id: UUID | None = None,
        envelopes: builtins.list[EnvelopePart] | None = None,
    ) -> TransferRead:
        """`transaction_id` is the id a phone already gave the entry; `envelopes` pay for what leaves the budget."""
        if key and (found := self.ob.request(key)) is not None:
            return self._replay(found.transaction_id, contact_id, data)
        contact = self.contacts.active(contact_id)
        if data.purpose not in ALLOWED[data.direction]:
            raise InvalidTransferPurposeError(
                f"money {data.direction} can be {', '.join(ALLOWED[data.direction])}, not a {data.purpose}!"
            )
        self._check_kind(data)
        account_id = self.contacts.own_account(data.account_id)
        try:
            entry = self.transactions.create(
                TransactionCreate(
                    date=data.date,
                    payee=contact.name,
                    comment=data.description,
                    postings=self._postings(contact.id, data, account_id),
                    envelopes=envelopes or [],
                ),
                commit=False,
                transaction_id=transaction_id,
            )
            self.ob.add_party(contact.id, entry.id, data.purpose, data.direction)
            obligation_id = None
            if data.purpose != "gift":
                owed = RECEIVABLE if data.direction == "sent" else PAYABLE
                obligation_id = self.ob.add_obligation(
                    contact.id, entry.id, data.purpose, owed, data.amount, outside=data.outside
                ).id
            self.remember(key, entry.id)
            self.netting.even_out([contact.id])
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return self._read(entry, self.ob.party_rows(transaction_id=entry.id)[0], obligation_id)

    @staticmethod
    def _check_kind(data: TransferCreate) -> None:
        """A gift is never kept outside the budget, and only a gift or money crossing the budget's edge has a category."""
        if data.purpose == "gift" and data.outside:
            raise InvalidTransferPurposeError("a gift is spending or income: it can't be kept outside the budget!")
        if data.category_id is not None and data.purpose != "gift" and not data.outside:
            raise InvalidTransferPurposeError("only a gift has a category: a loan is not spending or income!")

    def move(
        self,
        contact_id: UUID,
        data: TransferCreate,
        key: str | None = None,
        transaction_id: UUID | None = None,
        envelopes: builtins.list[EnvelopePart] | None = None,
    ) -> UUID:
        """Money that went to or came from a contact, as the "+" screen records it. Money coming from someone who owes you
        pays that back first (and going to someone you owe pays what you owe first); only the rest, or all of it when
        nothing is owed that way, is a new borrowing (from them) or loan (to them). Returns the entry's id."""
        if data.purpose not in ("loan", "borrowing"):
            raise InvalidTransferPurposeError("money moved with a contact is a loan or a borrowing here!")
        owes = RECEIVABLE if data.direction == "received" else PAYABLE
        owed = sum(
            (left for _, left in self.settlements.obligations.open_rows(contact_id, owes, outside=data.outside)),
            Decimal(0),
        )
        if owed <= 0:
            return self.record(contact_id, data, key, transaction_id, envelopes).id
        return self.settlements.record(
            contact_id,
            SettlementCreate(
                direction=data.direction,
                amount=data.amount,
                date=data.date,
                account_id=data.account_id,
                description=data.description,
                excess_as=data.purpose if data.amount > owed else None,
                outside=data.outside,
                category_id=data.category_id,
            ),
            key,
            transaction_id,
            envelopes,
        ).id

    def name_gift(self, transaction_id: UUID, contact_id: UUID | None, direction: str) -> None:
        """The contact an ordinary expense (`sent`) or income (`received`) was a gift to or from: it shows in their activity and
        nothing is owed. The caller saves it with the entry; None takes the name off."""
        for row in self.ob.party_rows(transaction_id=transaction_id):
            if row.purpose == "gift":
                self.db.delete(row)
        self.db.flush()
        if contact_id is not None:
            self.ob.add_party(self.contacts.active(contact_id).id, transaction_id, "gift", direction)

    def gift_of(self, transaction_id: UUID) -> UUID | None:
        """The contact an entry was a gift to or from, if it names one."""
        found = [r for r in self.ob.party_rows(transaction_id=transaction_id) if r.purpose == "gift"]
        return found[0].contact_id if found else None

    def opening_balance(
        self,
        contact_id: UUID,
        data: OpeningBalanceCreate,
        key: str | None = None,
        transaction_id: UUID | None = None,
        opening_id: UUID | None = None,
    ) -> TransferRead:
        """What the contact already owed before finode: against the system's Opening Balances account, so none of your own
        accounts move. They owe you (debit Assets:Cash:Contacts:X) or you owe them (credit Liabilities:Credit:Contacts:X);
        `outside` puts it on their Outside accounts instead, so it stays out of the budget. `transaction_id`
        and `opening_id` are what a phone already calls the entry and Opening Balances."""
        if key and (found := self.ob.request(key)) is not None:
            same = self.read(found.transaction_id)
            if (same.contact_id, same.purpose, same.amount, same.date, same.outside) != (
                contact_id,
                "opening",
                data.amount,
                data.date,
                data.outside,
            ):
                raise DuplicateRequestError("this idempotency key was already used for a different request!")
            return same
        contact = self.contacts.active(contact_id)
        ids = self.contacts.account_ids(contact.id)
        opening = self.accounts.opening_balances_account(opening_id).id
        receivable = data.direction == "receivable"
        mine, theirs = (
            (ids[role(RECEIVABLE, data.outside)], opening)
            if receivable
            else (opening, ids[role(PAYABLE, data.outside)])
        )
        try:
            entry = self.transactions.create(
                TransactionCreate(
                    date=data.date,
                    payee="Opening balance",
                    comment=data.description,
                    postings=[
                        PostingCreate(account_id=mine, side=PostingSide.DEBIT, amount=data.amount),
                        PostingCreate(account_id=theirs, side=PostingSide.CREDIT, amount=data.amount),
                    ],
                ),
                commit=False,
                transaction_id=transaction_id,
            )
            self.ob.add_party(contact.id, entry.id, "opening", "sent" if receivable else "received")
            made = self.ob.add_obligation(
                contact.id, entry.id, "opening", data.direction, data.amount, outside=data.outside
            )
            self.remember(key, entry.id)
            self.netting.even_out([contact.id])
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return self._read(entry, self.ob.party_rows(transaction_id=entry.id)[0], made.id)

    def _loan_rows(self, transaction_id: UUID, lock: bool = False):
        """The activity row and obligation of an entry that is already a loan or a borrowing (none for an ordinary entry).
        Anything else a contact made (a gift, a shared bill, a settlement, an opening balance) is changed on its own
        terms, not here; and nothing can change once something was settled against it."""
        party = self.ob.party_rows(transaction_id=transaction_id)
        if not party:
            return None, None
        if party[0].purpose not in ("loan", "borrowing"):
            raise InvalidTransferPurposeError(
                "only a loan or a borrowing can be changed here: change the rest on the contact's page!"
            )
        owed = self.ob.obligations(source_transaction_id=transaction_id, lock=lock)
        self.netting.release([o.id for o in owed])
        if self.ob.any_settled(owed):
            raise ConflictError("something was paid back against this: reverse that first!")
        return party[0], owed[0] if owed else None

    def convert(
        self,
        transaction_id: UUID,
        contact_id: UUID,
        data: TransferCreate,
        tags: builtins.list[str],
        related_id: UUID | None,
        envelopes: builtins.list[EnvelopePart] | None = None,
    ) -> TransferRead:
        """Make an existing entry a loan or a borrowing with a contact, in place: the entry keeps its id, tags, related
        link and (unless `envelopes` says others) its envelopes; its lines move to the contact's account, and it gets the
        activity row and the obligation. An entry that already is a loan or borrowing may change contact, side, amount,
        account, day or note, until anything is paid back."""
        if data.purpose not in ("loan", "borrowing"):
            raise InvalidTransferPurposeError("only a loan or a borrowing can be made from an entry!")
        contact = self.contacts.active(contact_id)
        self._check_kind(data)
        account_id = self.contacts.own_account(data.account_id)
        try:
            party, obligation = self._loan_rows(transaction_id, lock=True)
            changes = TransactionUpdate(
                date=data.date,
                payee=contact.name,
                comment=data.description,
                postings=self._postings(contact.id, data, account_id),
                tags=tags,
                related_id=related_id,
            )
            if envelopes is not None:
                changes.envelopes = envelopes
            self.transactions.update(transaction_id, changes, commit=False)
            owed = RECEIVABLE if data.direction == "sent" else PAYABLE
            if party is None:
                self.ob.add_party(contact.id, transaction_id, data.purpose, data.direction)
                self.ob.add_obligation(
                    contact.id, transaction_id, data.purpose, owed, data.amount, outside=data.outside
                )
            else:
                party.contact_id, party.purpose, party.direction = contact.id, data.purpose, data.direction
                self.db.add(party)
                if obligation is not None:  # pragma: no branch - a loan or a borrowing always has one
                    obligation.contact_id, obligation.source_type = contact.id, data.purpose
                    obligation.direction, obligation.original_amount = owed, data.amount
                    obligation.outside = data.outside
                    self.db.add(obligation)
            self.netting.even_out([contact.id])
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return self.read(transaction_id)

    def detach(self, transaction_id: UUID) -> bool:
        """Before a loan or borrowing is edited into an ordinary entry: its activity row and obligation go (the caller then
        saves the ordinary lines, and rolls everything back if that fails). False for an entry that is not one."""
        party, _ = self._loan_rows(transaction_id, lock=True)
        if party is None:
            return False
        self.ob.purge(transaction_id)
        self.netting.even_out([party.contact_id])
        return True

    def update_opening(self, transaction_id: UUID, data: OpeningBalanceUpdate) -> TransferRead:
        """Change an opening balance (the amount, the day, the note, who owes whom). The same entry is rewritten, so none
        of your accounts or budgets move. Once part of it was paid back the amount cannot go below that and the
        direction cannot change; the owed figures are read again under a row lock."""
        party = self._party(transaction_id)
        if party.purpose != "opening":
            raise InvalidTransferPurposeError("only an opening balance can be changed: reverse it and record it again!")
        contact = self.contacts.active(party.contact_id)
        obligation = self.ob.obligations(source_transaction_id=transaction_id, lock=True)[0]
        sent = data.model_fields_set
        try:
            self.netting.release([obligation.id])
            paid = self.ob.settled([obligation.id]).get(obligation.id, Decimal(0))
            direction = data.direction if "direction" in sent and data.direction else obligation.direction
            amount = data.amount if "amount" in sent and data.amount else obligation.original_amount
            if paid > 0 and direction != obligation.direction:
                raise ConflictError("part of this has been paid back: who owes whom can't change!")
            if amount < paid:
                raise InsufficientOutstandingBalanceError(
                    f"{paid:f} of this has been paid back: the amount can't go below that!"
                )
            ids = self.contacts.account_ids(contact.id)
            opening = self.accounts.opening_balances_account().id
            receivable = direction == "receivable"
            outside = obligation.outside
            debit, credit = (
                (ids[role(RECEIVABLE, outside)], opening) if receivable else (opening, ids[role(PAYABLE, outside)])
            )
            changes: dict = {
                "postings": [
                    PostingCreate(account_id=debit, side=PostingSide.DEBIT, amount=amount),
                    PostingCreate(account_id=credit, side=PostingSide.CREDIT, amount=amount),
                ]
            }
            if "date" in sent and data.date:
                changes["date"] = data.date
            if "description" in sent:
                changes["comment"] = data.description
            entry = self.transactions.update(transaction_id, TransactionUpdate(**changes), commit=False)
            if entry is None:
                raise InvalidTransferPurposeError("transfer not found!")
            obligation.original_amount, obligation.direction = amount, direction
            party.direction = "sent" if receivable else "received"
            self.db.add_all([obligation, party])
            self.netting.even_out([contact.id])
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return self.read(transaction_id)

    def _replay(self, transaction_id: UUID, contact_id: UUID, data: TransferCreate) -> TransferRead:
        """The same idempotency key again: the same transfer is returned, a different request with it is refused."""
        found = self.read(transaction_id)
        if (found.contact_id, found.direction, found.purpose, found.amount, found.date, found.outside) != (
            contact_id,
            data.direction,
            data.purpose,
            data.amount,
            data.date,
            data.outside,
        ):
            raise DuplicateRequestError("this idempotency key was already used for a different request!")
        return found

    # ---- reading -----------------------------------------------------------------------------------

    def _read(self, entry: TransactionRead, party: Dealing, obligation_id: UUID | None) -> TransferRead:
        side = PostingSide.CREDIT if party.direction == "sent" else PostingSide.DEBIT
        outside = self.contacts.outside_accounts()
        mine = next((p for p in entry.postings if p.side == side), None) if party.purpose != "opening" else None
        return TransferRead(
            id=entry.id,
            contact_id=party.contact_id,
            direction=party.direction,  # pyrefly: ignore[bad-argument-type]  # a database CHECK limits it
            purpose=party.purpose,  # pyrefly: ignore[bad-argument-type]  # a database CHECK limits it
            amount=sum((p.amount for p in entry.postings if p.side == PostingSide.DEBIT), Decimal(0)),
            date=entry.date,
            account_id=mine.account_id if mine else None,
            description=entry.comment,
            obligation_id=obligation_id,
            outside=any(p.account_id in outside for p in entry.postings),
        )

    def _party(self, transaction_id: UUID) -> Dealing:
        rows = [r for r in self.ob.party_rows(transaction_id=transaction_id) if r.purpose in TRANSFER_PURPOSES]
        if not rows:
            raise InvalidTransferPurposeError("transfer not found!")
        return rows[0]

    def read(self, transaction_id: UUID) -> TransferRead:
        party = self._party(transaction_id)
        entry = self.transactions.read(transaction_id)
        if entry is None:
            raise InvalidTransferPurposeError("transfer not found!")
        made = self.ob.obligations(source_transaction_id=transaction_id)
        return self._read(entry, party, made[0].id if made else None)

    def list(self, contact_id: UUID) -> builtins.list[TransferRead]:
        """A contact's transfers, newest first."""
        self.contacts.get(contact_id)
        rows = [r for r in self.ob.party_rows(contact_id=contact_id) if r.purpose in TRANSFER_PURPOSES]
        entries = self.transactions.read_many([r.transaction_id for r in rows])
        made = {o.source_transaction_id: o.id for o in self.ob.obligations(contact_id=contact_id)}
        reads = [self._read(entries[r.transaction_id], r, made.get(r.transaction_id)) for r in rows]
        return sorted(reads, key=lambda t: (t.date, str(t.id)), reverse=True)

    # ---- reversing ---------------------------------------------------------------------------------

    def reverse(self, transaction_id: UUID) -> None:
        """Undo a transfer for good: the entry, the obligation and the activity row go. Refused once anything has been
        settled against what it left owed (reverse that settlement first)."""
        party = self._party(transaction_id)
        obligations = self.ob.obligations(source_transaction_id=transaction_id, lock=True)
        try:
            self.netting.release([o.id for o in obligations])
            if self.ob.any_settled(obligations):
                raise ReversalBlockedError("something was settled against this: reverse the settlement first!")
            self.ob.purge(transaction_id)
            self.transactions.delete(transaction_id, commit=False)
            self.netting.even_out([party.contact_id])
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
