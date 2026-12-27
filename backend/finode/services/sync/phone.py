"""Makes the changes a phone sends (`POST /api/sync`): what the person did there, once each, through the same rules as
everywhere else (docs/developer/reference/sync.md, "Sending changes")."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from ...observability.refusals import note_refusal
from ...repositories.merges import MergeRepository
from ...repositories.sync import SyncRepository
from ...schemas.category import CategoryPart
from ...schemas.entry import EntryForm
from ...schemas.envelope import EnvelopePart
from ...schemas.sync import Action, Change, Delete, MoveMoney, Record, SortCategories, SortEnvelopes, SyncSend, SyncSent
from ..budget.envelope import EnvelopeService
from ..entries.entry import EntryService
from ..ledger.categorise import CategoriseService
from ..ledger.transaction import TransactionService

ONLINE = "an entry with a person on it can only be saved while you are online!"


def _now(merged: dict[UUID, UUID], named: UUID | None) -> UUID | None:
    return None if named is None else merged.get(named, named)


class PhoneService:
    def __init__(
        self,
        sr: SyncRepository,
        merges: MergeRepository,
        transactions: TransactionService,
        entries: EntryService,
        categorise: CategoriseService,
        envelopes: EnvelopeService,
    ):
        self.sr = sr
        self.merges = merges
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
                self._make(self._followed(sent.action))
        except IntegrityError as e:
            note_refusal(e)
            self.transactions.discard()
            return SyncSent(status="refused", reason="this was already saved: check it before saving it again!")
        except (ValueError, LookupError) as e:
            note_refusal(e)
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

    def _followed(self, action: Action) -> Action:
        """The change as the person would make it today: what it names that was merged away since is what it was merged
        into. Parts of a split that meet there are added up, as the merge itself adds them up in an entry."""
        match action:
            case Record() | Change():
                rows = action.form.rows
                now = self.merges.where(x for r in rows for x in (r.choice, r.category_id) if x is not None)
                moved = [
                    r.model_copy(update={"choice": _now(now, r.choice), "category_id": _now(now, r.category_id)})
                    for r in rows
                ]
                form = action.form.model_copy(update={"rows": moved})
                if form.envelopes:
                    form = form.model_copy(update={"envelopes": self._envelopes_now(form.envelopes)})
                return action.model_copy(update={"form": form})
            case SortCategories():
                sums = self._added_up([(p.category_id, p.amount) for p in action.parts])
                parts = [CategoryPart(category_id=i, amount=amount) for i, amount in sums]
                return action.model_copy(update={"parts": parts})
            case SortEnvelopes():
                return action.model_copy(update={"parts": self._envelopes_now(action.parts)})
            case MoveMoney():
                ends = {"from_envelope_id": action.move.from_envelope_id, "to_envelope_id": action.move.to_envelope_id}
                now = self.merges.where(x for x in ends.values() if x is not None)
                moved = {name: _now(now, x) for name, x in ends.items()}
                return action.model_copy(update={"move": action.move.model_copy(update=moved)})
            case Delete():
                return action

    def _envelopes_now(self, parts: list[EnvelopePart]) -> list[EnvelopePart]:
        sums = self._added_up([(p.envelope_id, p.amount) for p in parts])
        return [EnvelopePart(envelope_id=i, amount=amount) for i, amount in sums]

    def _added_up(self, parts: list[tuple[UUID, Decimal]]) -> list[tuple[UUID, Decimal]]:
        """The parts of a split where they are now. One named twice by the person stays twice: that is theirs to put
        right."""
        now = self.merges.where(i for i, _ in parts)
        if not now:
            return parts
        sums: dict[UUID, Decimal] = {}
        for i, amount in parts:
            place = now.get(i, i)
            sums[place] = sums.get(place, Decimal(0)) + amount
        return list(sums.items())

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
