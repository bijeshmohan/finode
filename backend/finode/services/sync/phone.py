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
from ...schemas.sync import (
    Action,
    AddAccount,
    AddCategory,
    AddEnvelope,
    Change,
    ChangeAccount,
    ChangeCategory,
    ChangeEnvelope,
    CloseAccount,
    Delete,
    DeleteAccount,
    DeleteTag,
    MergeEnvelope,
    MoveMoney,
    Record,
    RemoveCategory,
    RemoveEnvelope,
    RenameTag,
    ReopenAccount,
    ReopenCategory,
    SortCategories,
    SortEnvelopes,
    SyncSend,
    SyncSent,
)
from ..budget.envelope import EnvelopeService
from ..entries.entry import EntryService
from ..ledger.account import AccountService, Dated
from ..ledger.categorise import CategoriseService
from ..ledger.category import CategoryService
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
        accounts: AccountService,
        categories: CategoryService,
    ):
        self.sr = sr
        self.merges = merges
        self.transactions = transactions
        self.entries = entries
        self.categorise = categorise
        self.envelopes = envelopes
        self.accounts = accounts
        self.categories = categories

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
        before = self.sr.head()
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
        return SyncSent(status="done", revision=made.revision, before=before)

    def _overtaken(self, action: Action) -> SyncSent | None:
        """What someone else did since the phone last looked, when that stands in the way. Only an entry can clash: a
        change to an account, a category, an envelope or a tag says just what the person changed of it, and the last one
        to say it is right."""
        match action:
            case Record() | MoveMoney() | AddAccount() | AddCategory() | AddEnvelope():
                return None
            case Change() | Delete() | SortCategories() | SortEnvelopes():
                if self.sr.has_entry(action.id):
                    clash = self.sr.entry_revision(action.id) > action.based_on
                    return SyncSent(status="clash") if clash else None
            case RenameTag() | DeleteTag():
                if self.transactions.has_tag(action.tag):
                    return None
            case ChangeEnvelope() | RemoveEnvelope() | MergeEnvelope():
                if self.envelopes.has(action.id):
                    return None
            case _:
                if self.accounts.ar.read(action.id) is not None:
                    return None
        # Gone there and here: both wanted the same, and there is nothing left to do.
        going = Delete | DeleteAccount | RemoveCategory | RemoveEnvelope | MergeEnvelope | DeleteTag
        return SyncSent(status="done" if isinstance(action, going) else "gone", revision=self.sr.head())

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
            case MergeEnvelope():
                into = self.merges.where([action.into]).get(action.into, action.into)
                return action.model_copy(update={"into": into})
            case _:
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
            case AddEnvelope() | ChangeEnvelope() | RemoveEnvelope() | MergeEnvelope():
                self._make_envelope(action)
            case AddCategory() | ChangeCategory() | RemoveCategory() | ReopenCategory():
                self._make_category(action)
            case RenameTag():
                self.transactions.rename_tag(action.tag, action.name)
            case DeleteTag():
                self.transactions.delete_tag(action.tag)
            case _:
                self._make_account(action)

    def _make_account(self, action: AddAccount | ChangeAccount | CloseAccount | ReopenAccount | DeleteAccount) -> None:
        match action:
            case AddAccount():
                same = self.accounts.same(action.account)
                if same is not None and action.account.balance == 0:
                    self._is_there(action.id, same)
                    return
                self.accounts.create(action.account, account_id=action.id, dated=self._dated(action))
            case ChangeAccount():
                self.accounts.update(action.id, action.change, self._dated(action))
            case CloseAccount():
                self.accounts.close(action.id, action.date)
            case ReopenAccount():
                self.accounts.reopen(action.id)
            case DeleteAccount():
                self.accounts.delete(action.id)

    def _dated(self, action: AddAccount | ChangeAccount) -> Dated:
        """The day and the ids of a balance set on a phone. When there is an Opening Balances account by now, what the
        phone called it means that one from here on (saved with the change)."""
        there, called = self.accounts.find_opening_balances(), action.opening_id
        if called is not None and there is not None and there != called and not self.merges.where([called]):
            self.merges.record(called, there)
        return Dated(action.date, action.entry_id, action.opening_id)

    def _make_category(self, action: AddCategory | ChangeCategory | RemoveCategory | ReopenCategory) -> None:
        match action:
            case AddCategory():
                same = self.categories.same(action.category)
                if same is not None:
                    self._is_there(action.id, same)
                    return
                self.categories.create(action.category, action.id)
            case ChangeCategory():
                tint = {"tint": None} if action.own_tint else {}
                self.categories.update(action.id, action.change.model_copy(update=tint))
            case RemoveCategory():
                self.categories.delete(action.id, action.date)
            case ReopenCategory():
                self.categories.reopen(action.id)

    def _make_envelope(self, action: AddEnvelope | ChangeEnvelope | RemoveEnvelope | MergeEnvelope) -> None:
        match action:
            case AddEnvelope():
                same = self.envelopes.same(action.envelope)
                if same is not None:
                    self._is_there(action.id, same)
                    return
                self.envelopes.create(action.envelope, action.id)
            case ChangeEnvelope():
                self.envelopes.update(action.id, action.change)
            case RemoveEnvelope():
                self.envelopes.delete(action.id, action.date, action.move_id)
            case MergeEnvelope():
                self.envelopes.merge(action.id, action.into)

    def _is_there(self, made_here: UUID, same: UUID) -> None:
        """The person added the same one elsewhere while this phone was offline: theirs from here on is that one, and what
        they went on to do with it on the phone follows it there, as after a merge."""
        self.merges.record(made_here, same)
        self.merges.db.commit()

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
