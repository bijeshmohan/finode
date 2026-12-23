"""Makes the changes a phone sends (`POST /api/sync`): what the person did there, once each, through the same rules as
everywhere else (docs/developer/reference/sync.md, "Sending changes")."""

from uuid import UUID

from sqlalchemy.exc import IntegrityError

from ..repositories.sync import SyncRepository
from ..schemas.entry import EntryForm
from ..schemas.sync import Action, Change, Delete, MoveMoney, Record, SortCategories, SortEnvelopes, SyncSend, SyncSent
from .categorise import CategoriseService
from .entry import EntryService
from .envelope import EnvelopeService
from .transaction import TransactionService

ONLINE = "an entry with a person on it can only be saved while you are online!"


class PhoneService:
    def __init__(
        self,
        sr: SyncRepository,
        transactions: TransactionService,
        entries: EntryService,
        categorise: CategoriseService,
        envelopes: EnvelopeService,
    ):
        self.sr = sr
        self.transactions = transactions
        self.entries = entries
        self.categorise = categorise
        self.envelopes = envelopes

    def send(self, sent: SyncSend) -> SyncSent:
        """Make one change, or say why not. The change and its receipt are saved in one commit."""
        epoch = self.sr.take_turn()
        if epoch != sent.epoch:
            self.transactions.discard()
            return SyncSent(status="reset")
        if (receipt := self.sr.receipt(sent.key)) is not None:
            revision = receipt.revision
            self.transactions.discard()
            return SyncSent(status="done", revision=revision)
        if (stopped := self._overtaken(sent.action)) is not None:
            self.transactions.discard()
            return stopped
        try:
            with self.sr.receipted(sent.key):
                self._make(sent.action)
        except IntegrityError:
            self.transactions.discard()
            return SyncSent(status="refused", reason="this was already saved: check it before saving it again!")
        except (ValueError, LookupError) as e:
            self.transactions.discard()
            return SyncSent(status="refused", reason=str(e))
        made = self.sr.receipt(sent.key)
        if made is None:
            raise RuntimeError(f"a phone's '{sent.action.do}' was made without its receipt!")
        return SyncSent(status="done", revision=made.revision)

    def _overtaken(self, action: Action) -> SyncSent | None:
        """What someone else did to the entry since the phone last saw it, when that stands in the way."""
        if isinstance(action, Record | MoveMoney):
            return None
        if not self.sr.has_entry(action.id):
            # Deleted there and here: both wanted the same, and there is nothing left to do.
            return SyncSent(status="done" if isinstance(action, Delete) else "gone", revision=self.sr.head())
        if self.sr.entry_revision(action.id) > action.based_on:
            return SyncSent(status="clash")
        return None

    def _make(self, action: Action) -> None:
        match action:
            case Record():
                self.entries.create(self._ordinary(action.form), transaction_id=action.id)
            case Change():
                self._ordinary(action.form)
                self._not_with_people(action.id)
                self.entries.update(action.id, action.form)
            case Delete():
                self.transactions.delete(action.id)
            case SortCategories():
                self.categorise.set_split(action.id, action.parts)
            case SortEnvelopes():
                self.envelopes.set_split(action.id, action.parts)
            case MoveMoney():
                if action.move.date is None:
                    raise ValueError("say which day the money moved!")
                self.envelopes.move(action.move, action.id)

    def _ordinary(self, form: EntryForm) -> EntryForm:
        """A form a phone may send later: nobody on it, and dated, because "today" is over by the time it arrives."""
        if self.entries.with_people(form):
            raise ValueError(ONLINE)
        if form.date is None:
            raise ValueError("say which day this was!")
        return form

    def _not_with_people(self, transaction_id: UUID) -> None:
        if self.entries.contacts.made_of(transaction_id):
            raise ValueError(ONLINE)
