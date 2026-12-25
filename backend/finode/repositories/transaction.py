"""Persistence for transactions and postings, always filtered by the user's id."""

import builtins
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import cast
from uuid import UUID

from sqlalchemy import and_, case, not_, or_, update
from sqlalchemy.orm import aliased
from sqlmodel import Session, col, func, select

from ..clock import LAST_DAY
from ..models.account import Account
from ..models.contact import Dealing, Request
from ..models.tag import Tag, TransactionTag
from ..models.transaction import Posting, PostingSide, Transaction
from ..models.utils import utc_now, without_nul
from ..schemas.transaction import PostingCreate, RelatedRef, TransactionCreate, TransactionUpdate
from ..tags import clean_tag
from .cache import remember, remembered
from .category import CategoryRepository
from .envelope import EntryMove, EnvelopeRepository, Parts
from .merges import MergeRepository

# What the application writes itself (an opening balance, an adjustment): not a merchant to filter by.
SYSTEM_PAYEES = ("Opening balance", "Balance adjustment")


@dataclass(frozen=True)
class NewEntry:
    """An entry to write, with what only its writer knows: who made it and last changed it (differing only in a
    restore, which brings both back)."""

    data: TransactionCreate
    created_via: str | None = None
    updated_via: str | None = None
    # How its money that crossed the budget's edge is split across envelopes, checked (services/envelope_split.py).
    parts: Parts = ()
    # The id a phone gave it while it was offline.
    id: UUID | None = None


def _signed(side: PostingSide, amount: Decimal) -> Decimal:
    return amount if side == PostingSide.DEBIT else -amount


class TransactionRepository:
    def __init__(self, db: Session, uid: UUID):
        self.db = db
        self.uid = uid
        self.er = EnvelopeRepository(db, uid)

    def create(
        self,
        data: TransactionCreate,
        origin: str | None = None,
        parts: Parts = (),
        transaction_id: UUID | None = None,
    ) -> Transaction:
        return self.write([NewEntry(data, origin, origin, parts, transaction_id)])[0]

    def create_many(
        self,
        items: Sequence[TransactionCreate],
        origin: str | None = None,
        parts: Sequence[Parts] | None = None,
    ) -> builtins.list[Transaction]:
        """Several entries written together, each with its envelope split when `parts` has one for each."""
        splits: Sequence[Parts] = parts if parts is not None else [()] * len(items)
        return self.write(
            [NewEntry(data, origin, origin, parts=split) for data, split in zip(items, splits, strict=True)]
        )

    def write(self, entries: Sequence[NewEntry]) -> builtins.list[Transaction]:
        """The entries go in one insert, their lines in another and their tags in a third, however many there are: a
        batch, an import and a restore cost the same few round trips for ten entries as for ten thousand. What they
        moved across the budget's edge goes in the budget ledger with them (its moves and legs, one insert each)."""
        # Before anything is written: the account list the checks read is still remembered, so this asks nothing more.
        targets = self._line_accounts([entry.data.postings for entry in entries])
        ledger = self.er.ledger()
        book_id = ledger.book_id
        flows = self._flows(
            [
                [(account_id, p.side, p.amount) for p, account_id in zip(entry.data.postings, lines, strict=True)]
                for entry, lines in zip(entries, targets, strict=True)
            ]
        )
        made: builtins.list[Transaction] = []
        for entry in entries:
            fields = entry.data.model_dump(exclude={"postings", "tags", "envelopes"})
            transaction = Transaction(
                **({"id": entry.id} if entry.id else {}),
                **fields,
                user_id=self.uid,
                book_id=book_id,
                created_via=entry.created_via,
                updated_via=entry.updated_via,
            )
            self.db.add(transaction)
            made.append(transaction)
        self.db.flush()
        for entry, transaction, lines in zip(entries, made, targets, strict=True):
            for posting, account_id in zip(entry.data.postings, lines, strict=True):
                values = posting.model_dump(exclude={"category_id", "account_id"})
                self.db.add(
                    Posting(
                        **values,
                        account_id=account_id,
                        transaction_id=transaction.id,
                        user_id=self.uid,
                        book_id=transaction.book_id,
                    )
                )
        self.db.flush()
        self.er.post_entries(
            (
                EntryMove(transaction.id, transaction.date, flow, owed, entry.parts)
                for entry, transaction, (flow, owed) in zip(entries, made, flows, strict=True)
            ),
            ledger,
        )
        self._tag_new({transaction.id: entry.data.tags for entry, transaction in zip(entries, made, strict=True)})
        return made

    # ---- the budget ledger -----------------------------------------------------------------------

    def _flows(
        self, entries: Sequence[Sequence[tuple[UUID, PostingSide, Decimal]]]
    ) -> builtins.list[tuple[Decimal, Decimal]]:
        """What each entry's lines (account, side, amount) moved across the budget's edge (below zero money left the
        budget, above zero it came in: services/envelope_split.py says it in words), and how much more is owed on
        Credit accounts after it (below zero: less)."""
        budget, credit = self.er.budget_accounts(), self.er.credit_accounts()

        def total(lines: Sequence[tuple[UUID, PostingSide, Decimal]], accounts: set[UUID]) -> Decimal:
            return sum((_signed(s, a) for account, s, a in lines if account in accounts), Decimal(0))

        return [(total(lines, budget), -total(lines, credit)) for lines in entries]

    def repost(self, transaction_id: UUID, parts: Parts | None = None) -> None:
        """Make an entry's move in the budget ledger what its lines and its day say now, with this envelope split (the
        one it has when none is given). Nothing is committed."""
        transaction = self.read(transaction_id)
        if transaction is None:
            return
        if parts is None:
            parts = self.er.spends_of([transaction_id]).get(transaction_id, [])
        flow, owed = self._flows([[(p.account_id, p.side, p.amount) for p in self.postings(transaction_id)]])[0]
        self.er.repost_entries([EntryMove(transaction_id, transaction.date, flow, owed, parts)])

    def entry_moves(self, splits: Mapping[UUID, Parts] | None = None) -> builtins.list[EntryMove]:
        """What the budget ledger should say of every entry, with the splits it has (or the ones given instead)."""
        if splits is None:
            kept: dict[UUID, builtins.list[tuple[UUID, Decimal]]] = {}
            for transaction_id, envelope_id, amount, _ in self.er.spend_rows():
                kept.setdefault(transaction_id, []).append((envelope_id, amount))
            splits = kept
        days: dict[UUID, date] = {}
        lines: dict[UUID, builtins.list[tuple[UUID, PostingSide, Decimal]]] = {}
        for row in self.posting_rows(LAST_DAY):
            days[row.transaction_id] = row.date
            lines.setdefault(row.transaction_id, []).append((row.account_id, row.side, row.amount))
        flows = self._flows(builtins.list(lines.values()))
        return [
            EntryMove(t, days[t], flow, owed, splits.get(t, ())) for t, (flow, owed) in zip(lines, flows, strict=True)
        ]

    def repost_all(self, splits: Mapping[UUID, Parts] | None = None) -> None:
        """Bring the whole budget ledger in step with the books, after lines or accounts were changed in bulk (an older
        backup converted on restore). Nothing is committed."""
        self.er.repost_entries(self.er.out_of_step(self.entry_moves(splits)))

    def _line_accounts(self, entries: Sequence[Sequence[PostingCreate]]) -> builtins.list[builtins.list[UUID]]:
        """The account each line of each entry posts to. A category is an account (2026-12-19): a line that names one
        on the Expenses or Income root (or names only the category) posts to the category's account. A category named
        on any other line (SIP on a fund's line, from before crossing the budget's edge stopped needing one) is not
        kept: that entry is a transfer."""
        categories = CategoryRepository(self.db, self.uid).ids()

        def target(p: PostingCreate) -> UUID:
            if p.category_id in categories and (p.account_id is None or p.account_id in categories):
                return p.category_id
            if p.account_id is None:
                raise ValueError("the line has no account!")
            return p.account_id

        return [[target(p) for p in postings] for postings in entries]

    def read(self, transaction_id: UUID) -> Transaction | None:
        statement = select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.user_id == self.uid,
        )
        transaction = self.db.exec(statement).first()
        return transaction

    def owned_by_contacts(self, transaction_id: UUID, but: Collection[str] = ()) -> bool:
        """Whether a contact's activity (a loan, a shared expense, a settlement) is built on this entry, leaving out the
        purposes in `but`. A gift is an ordinary entry that only names the person, so it is not."""
        return (
            self.db.exec(
                select(Dealing.id).where(
                    Dealing.user_id == self.uid,
                    Dealing.transaction_id == transaction_id,
                    col(Dealing.purpose).not_in(["gift", *but]),
                )
            ).first()
            is not None
        )

    def related_to(self, transaction_id: UUID) -> builtins.list[Transaction]:
        """The entries that point at this one, oldest first."""
        return self.db.exec(
            select(Transaction)
            .where(Transaction.related_id == transaction_id, Transaction.user_id == self.uid)
            .order_by(Transaction.date, Transaction.created)
        ).all()

    def read_many(self, transaction_ids: builtins.list[UUID]) -> dict[UUID, Transaction]:
        """Several transactions in one query."""
        if not transaction_ids:
            return {}
        rows = self.db.exec(
            select(Transaction).where(col(Transaction.id).in_(list(transaction_ids)), Transaction.user_id == self.uid)
        ).all()
        return {t.id: t for t in rows}

    def related_refs(self, ids: builtins.list[UUID | None]) -> dict[UUID, RelatedRef]:
        """For each earlier entry that others are related to: its date and what it came to (its debits). Two queries
        however many, none when nothing is related."""
        found = self.read_many(builtins.list({i for i in ids if i is not None}))
        postings = self.postings_for_transactions(builtins.list(found))
        return {
            transaction_id: RelatedRef(
                id=transaction_id,
                date=t.date,
                amount=sum(
                    (p.amount for p in postings.get(transaction_id, []) if p.side == PostingSide.DEBIT), Decimal("0.00")
                ),
            )
            for transaction_id, t in found.items()
        }

    def _matching(
        self,
        account_ids: builtins.list[UUID] | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        text: str | None = None,
        kind: str | None = None,
        kind_accounts: tuple[builtins.list[UUID], builtins.list[UUID]] | None = None,
        also_ids: builtins.list[UUID] | None = None,
        payee: str | None = None,
        source: str | None = None,
        external_id: str | None = None,
        tag: str | None = None,
    ):
        """The transactions that match, unordered (what `list` pages through and `count` counts)."""
        statement = select(Transaction).where(Transaction.user_id == self.uid)
        if text:
            text = without_nul(text)
            named = (
                select(Posting.transaction_id)
                .join(Account, Account.id == Posting.account_id)
                .where(Posting.user_id == self.uid, col(Account.name).icontains(text, autoescape=True))
            )
            statement = statement.where(
                or_(
                    col(Transaction.payee).icontains(text, autoescape=True),
                    col(Transaction.comment).icontains(text, autoescape=True),
                    col(Transaction.id).in_(named),
                )
            )
        if kind and kind_accounts is not None:
            expense_ids, income_ids = kind_accounts
            spends = col(Transaction.id).in_(
                select(Posting.transaction_id).where(
                    Posting.user_id == self.uid,
                    Posting.side == PostingSide.DEBIT,
                    col(Posting.account_id).in_(expense_ids),
                )
            )
            earns = col(Transaction.id).in_(
                select(Posting.transaction_id).where(
                    Posting.user_id == self.uid,
                    Posting.side == PostingSide.CREDIT,
                    col(Posting.account_id).in_(income_ids),
                )
            )
            # The same order as the rows are told apart in the list: spending first, then income, else a transfer.
            statement = statement.where(
                {
                    "expense": spends,
                    "income": and_(earns, not_(spends)),
                    "transfer": and_(not_(spends), not_(earns)),
                }[kind]
            )
        if account_ids is not None:
            statement = statement.where(
                col(Transaction.id).in_(
                    select(Posting.transaction_id).where(
                        col(Posting.account_id).in_(account_ids),
                        Posting.user_id == self.uid,
                    )
                )
            )
        if also_ids is not None:  # the entry must have a line labelled with one of these categories
            statement = statement.where(
                col(Transaction.id).in_(
                    select(Posting.transaction_id).where(
                        col(Posting.category_id).in_(also_ids), Posting.user_id == self.uid
                    )
                )
            )
        if payee:  # exactly this payee, capitals aside
            statement = statement.where(func.lower(Transaction.payee) == without_nul(payee).strip().lower())
        if tag:
            statement = statement.where(
                col(Transaction.id).in_(
                    select(TransactionTag.transaction_id)
                    .join(Tag, Tag.id == TransactionTag.tag_id)
                    .where(Tag.user_id == self.uid, Tag.name == clean_tag(tag))
                )
            )
        if source:
            statement = statement.where(Transaction.source == without_nul(source).strip().lower())
        if external_id:
            statement = statement.where(Transaction.external_id == without_nul(external_id).strip())
        if date_from is not None:
            statement = statement.where(Transaction.date >= date_from)
        if date_to is not None:
            statement = statement.where(Transaction.date <= date_to)
        return statement

    def count_matching(self, *args, **kwargs) -> int:
        """How many transactions match (the same filters as `list`, which has no paging here)."""
        statement = self._matching(*args, **kwargs)
        return self.db.exec(select(func.count()).select_from(statement.subquery())).one()

    def list(
        self,
        account_ids: builtins.list[UUID] | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        limit: int | None = None,
        offset: int = 0,
        text: str | None = None,
        kind: str | None = None,
        kind_accounts: tuple[builtins.list[UUID], builtins.list[UUID]] | None = None,
        also_ids: builtins.list[UUID] | None = None,
        payee: str | None = None,
        source: str | None = None,
        external_id: str | None = None,
        tag: str | None = None,
    ) -> builtins.list[Transaction]:
        """Transactions, newest first. `text` matches the payee, the note or the name of an account used; `kind`
        (expense, income or transfer) is told by `kind_accounts`, the Expenses account and the Income account."""
        statement = self._matching(
            account_ids, date_from, date_to, text, kind, kind_accounts, also_ids, payee, source, external_id, tag
        )
        statement = statement.order_by(col(Transaction.date).desc(), col(Transaction.created).desc())
        statement = statement.offset(offset)
        if limit is not None:
            statement = statement.limit(limit)
        transactions = self.db.exec(statement).all()
        return transactions

    def nearest_day(self, first: date, last: date, today: date) -> date | None:
        """The day of the entry nearest to a stretch of days that has none: the latest before `first`, or else the
        earliest after `last`, up to today. None when there is nothing at all."""
        day = col(Transaction.date)
        before, after = self.db.exec(
            select(
                func.max(case((day < first, day))),
                func.min(case((and_(day > last, day <= today), day))),
            ).where(Transaction.user_id == self.uid)
        ).one()
        return before or after

    # ---- tags ------------------------------------------------------------------------------------------------------

    def tag_names(self, transaction_id: UUID) -> builtins.list[str]:
        """The names of the tags on one entry, A to Z."""
        return self.tag_map([transaction_id]).get(transaction_id, [])

    def tag_map(self, transaction_ids: builtins.list[UUID]) -> dict[UUID, builtins.list[str]]:
        """The tag names of several entries in one query (a list must not ask once per row)."""
        found: dict[UUID, builtins.list[str]] = {}
        if not transaction_ids:
            return found
        rows = self.db.exec(
            select(TransactionTag.transaction_id, Tag.name)
            .join(Tag, Tag.id == TransactionTag.tag_id)
            .where(col(TransactionTag.transaction_id).in_(transaction_ids), TransactionTag.user_id == self.uid)
            .order_by(Tag.name)
        ).all()
        for transaction_id, name in rows:
            found.setdefault(transaction_id, []).append(name)
        return found

    def all_tag_map(self) -> dict[UUID, builtins.list[str]]:
        """The tag names of every entry (for a backup: no list of ids, so any number of entries is fine)."""
        found: dict[UUID, builtins.list[str]] = {}
        for transaction_id, name in self.db.exec(
            select(TransactionTag.transaction_id, Tag.name)
            .join(Tag, Tag.id == TransactionTag.tag_id)
            .where(TransactionTag.user_id == self.uid)
            .order_by(Tag.name)
        ).all():
            found.setdefault(transaction_id, []).append(name)
        return found

    def count_tags(self) -> int:
        return self.db.exec(select(func.count()).select_from(Tag).where(Tag.user_id == self.uid)).one()

    def existing_tags(self, names: builtins.list[str]) -> set[str]:
        """Which of these names are tags of the person's already (one query however many names)."""
        if not names:
            return set()
        return set(self.db.exec(select(Tag.name).where(Tag.user_id == self.uid, col(Tag.name).in_(names))).all())

    def _tags_named(self, names: set[str]) -> dict[str, Tag]:
        """The person's tags of these names, the ones that do not exist yet made: one read and one write."""
        if not names:
            return {}
        tags = {
            row.name: row for row in self.db.exec(select(Tag).where(Tag.user_id == self.uid, col(Tag.name).in_(names)))
        }
        for name in sorted(names - tags.keys()):  # the same order on every run
            tags[name] = Tag(user_id=self.uid, name=name)
            self.db.add(tags[name])
        self.db.flush()
        return tags

    def _tag_new(self, tags: dict[UUID, builtins.list[str]]) -> None:
        """Tag entries that have just been made (so have no tags to take off): asked and written once for all of them."""
        named = self._tags_named({name for names in tags.values() for name in names})
        for transaction_id, names in tags.items():
            for name in names:
                self.db.add(TransactionTag(transaction_id=transaction_id, tag_id=named[name].id, user_id=self.uid))
        self.db.flush()

    def set_tags(self, transaction_id: UUID, names: builtins.list[str]) -> None:
        """Make the entry's tags exactly these (already cleaned) names: tags that do not exist yet are made, tags no entry
        carries any more are removed."""
        existing = self._tags_named(set(names))
        wanted = {existing[name].id for name in names}
        links = self.db.exec(
            select(TransactionTag).where(
                TransactionTag.transaction_id == transaction_id, TransactionTag.user_id == self.uid
            )
        ).all()
        have = {link.tag_id for link in links}
        dropped = [link for link in links if link.tag_id not in wanted]
        for link in dropped:
            self.db.delete(link)
        for tag_id in wanted - have:
            self.db.add(TransactionTag(transaction_id=transaction_id, tag_id=tag_id, user_id=self.uid))
        self.db.flush()
        if dropped:  # only taking a tag off an entry can leave it unused
            self.drop_unused_tags()

    def drop_unused_tags(self) -> None:
        """A tag exists only while an entry carries it."""
        used = select(TransactionTag.tag_id).where(TransactionTag.user_id == self.uid)
        for tag in self.db.exec(select(Tag).where(Tag.user_id == self.uid, col(Tag.id).not_in(used))).all():
            self.db.delete(tag)
        self.db.flush()

    def tag_stats(self) -> builtins.list[tuple[str, int, date]]:
        """Every tag with how many entries carry it and the day of the latest, the most used first."""
        rows = self.db.exec(
            select(Tag.name, func.count(), func.max(Transaction.date))
            .join(TransactionTag, TransactionTag.tag_id == Tag.id)
            .join(Transaction, Transaction.id == TransactionTag.transaction_id)
            .where(Tag.user_id == self.uid)
            .group_by(Tag.name)
            .order_by(func.count().desc(), Tag.name)
        ).all()
        return [(name, count, last) for name, count, last in rows]

    def payee_tags(self, payee: str) -> builtins.list[str]:
        """The tags on the entries of one payee (capitals aside), the most used with it first."""
        rows = self.db.exec(
            select(Tag.name)
            .join(TransactionTag, TransactionTag.tag_id == Tag.id)
            .join(Transaction, Transaction.id == TransactionTag.transaction_id)
            .where(Tag.user_id == self.uid, func.lower(Transaction.payee) == payee.strip().lower())
            .group_by(Tag.name)
            .order_by(func.count().desc(), func.max(Transaction.date).desc(), Tag.name)
        ).all()
        return list(rows)

    def tagged(self) -> builtins.list[Transaction]:
        """The entries that carry at least one tag, newest first."""
        statement = (
            select(Transaction)
            .where(
                Transaction.user_id == self.uid,
                col(Transaction.id).in_(
                    select(TransactionTag.transaction_id).where(TransactionTag.user_id == self.uid)
                ),
            )
            .order_by(col(Transaction.date).desc(), col(Transaction.created).desc())
        )
        return self.db.exec(statement).all()

    def rename_tag(self, old: str, new: str) -> None:
        """Give a tag a new name. When the new name is another tag of the person's, the two become one."""
        tag = self.db.exec(select(Tag).where(Tag.user_id == self.uid, Tag.name == old)).first()
        if tag is None:
            raise LookupError(f"no tag is called '{old}'!")
        target = self.db.exec(select(Tag).where(Tag.user_id == self.uid, Tag.name == new)).first()
        if target is None:
            tag.name = new
            self.db.add(tag)
            self.db.flush()
            return
        already = set(
            self.db.exec(
                select(TransactionTag.transaction_id).where(
                    TransactionTag.user_id == self.uid, TransactionTag.tag_id == target.id
                )
            ).all()
        )
        for link in self.db.exec(
            select(TransactionTag).where(TransactionTag.tag_id == tag.id, TransactionTag.user_id == self.uid)
        ).all():
            if link.transaction_id not in already:
                self.db.add(TransactionTag(transaction_id=link.transaction_id, tag_id=target.id, user_id=self.uid))
            self.db.delete(link)
        self.db.flush()
        self.db.delete(tag)
        self.db.flush()

    def delete_tag(self, name: str) -> int:
        """Take a tag off every entry and remove it; returns how many entries had it."""
        tag = self.db.exec(select(Tag).where(Tag.user_id == self.uid, Tag.name == name)).first()
        if tag is None:
            raise LookupError(f"no tag is called '{name}'!")
        links = self.db.exec(
            select(TransactionTag).where(TransactionTag.user_id == self.uid, TransactionTag.tag_id == tag.id)
        ).all()
        for link in links:
            self.db.delete(link)
        self.db.flush()
        self.db.delete(tag)
        self.db.flush()
        return len(links)

    def payees(self, limit: int = 300) -> builtins.list[tuple[str, int]]:
        """The payees used, the most used first (one spelling each: the newest entry's)."""
        rows = self.db.exec(
            select(func.lower(Transaction.payee), func.max(Transaction.payee), func.count())
            .where(
                Transaction.user_id == self.uid,
                col(Transaction.payee).is_not(None),
                col(Transaction.payee).not_in(SYSTEM_PAYEES),
            )
            .group_by(func.lower(Transaction.payee))
            .order_by(func.count().desc(), func.lower(Transaction.payee))
            .limit(limit)
        ).all()
        return [(name, count) for _, name, count in rows if name]

    def postings(self, transaction_id: UUID) -> builtins.list[Posting]:
        statement = select(Posting).where(
            Posting.transaction_id == transaction_id,
            Posting.user_id == self.uid,
        )
        postings = self.db.exec(statement).all()
        return postings

    def postings_for_transactions(self, transaction_ids: builtins.list[UUID]) -> dict[UUID, builtins.list[Posting]]:
        """The postings of several transactions in one query (a list of transactions must not ask once per row), each
        entry's in the order they were written: the phones, which work the same pages out, name the lines in that order."""
        grouped: dict[UUID, builtins.list[Posting]] = {}
        if not transaction_ids:
            return grouped
        for posting in self.db.exec(
            select(Posting)
            .where(col(Posting.transaction_id).in_(transaction_ids), Posting.user_id == self.uid)
            .order_by(col(Posting.created), col(Posting.id))
        ).all():
            grouped.setdefault(posting.transaction_id, []).append(posting)
        return grouped

    def retarget_posting(self, posting_id: UUID, account_id: UUID) -> None:
        """Point one line at another account (the cash-flow conversion, which calls `repost_all` when it is done).
        Nothing is committed."""
        self.db.exec(
            update(Posting).where(Posting.user_id == self.uid, Posting.id == posting_id).values(account_id=account_id)
        )

    def posting_rows(self, date_to: date):
        """Every posting of transactions dated up to a day, as (transaction, account, side, amount, date) rows: what the
        budget is worked out from, without payees, notes or timestamps. One query, remembered for the request."""
        statement = (
            select(
                Posting.transaction_id,
                Posting.account_id,
                Posting.side,
                Posting.amount,
                Transaction.date,
                Posting.category_id,
            )
            .join(Transaction, Transaction.id == Posting.transaction_id)
            .where(Posting.user_id == self.uid, Transaction.user_id == self.uid, Transaction.date <= date_to)
        )
        return list(remembered(self.db, ("posting_rows", self.uid, date_to), lambda: self.db.exec(statement).all()))

    def all_postings(self) -> builtins.list[Posting]:
        return self.db.exec(select(Posting).where(Posting.user_id == self.uid)).all()

    def count(self) -> int:
        return self.db.exec(select(func.count()).select_from(Transaction).where(Transaction.user_id == self.uid)).one()

    def find_by_reference(self, source: str, external_id: str) -> Transaction | None:
        """The person's entry that a source gave this reference, if there is one. Remembered for the request: recording
        asks once whether the reference is taken, not once for each check."""
        statement = select(Transaction).where(
            Transaction.user_id == self.uid, Transaction.source == source, Transaction.external_id == external_id
        )
        return remembered(
            self.db, ("reference", self.uid, source, external_id), lambda: self.db.exec(statement).first()
        )

    def find_by_references(self, references: Sequence[tuple[str, str]]) -> dict[tuple[str, str], Transaction]:
        """The person's entries that carry any of these (source, reference) pairs, in one query; every pair asked
        about is remembered, found or not, so `find_by_reference` asks nothing more for them."""
        found: dict[tuple[str, str], Transaction] = {}
        if not references:
            return found
        statement = select(Transaction).where(
            Transaction.user_id == self.uid,
            col(Transaction.source).in_({source for source, _ in references}),
            col(Transaction.external_id).in_({external_id for _, external_id in references}),
        )
        wanted = set(references)
        for transaction in self.db.exec(statement).all():
            key = (cast(str, transaction.source), cast(str, transaction.external_id))
            if key in wanted:
                found[key] = transaction
        for source, external_id in wanted:
            remember(self.db, ("reference", self.uid, source, external_id), found.get((source, external_id)))
        return found

    def transactions_touching(self, account_id: UUID) -> builtins.list[UUID]:
        """The entries that have a posting on the account."""
        return list(
            self.db.exec(
                select(Posting.transaction_id)
                .where(Posting.user_id == self.uid, Posting.account_id == account_id)
                .distinct()
            ).all()
        )

    def opposite_sides(self, a: UUID, b: UUID) -> int:
        """How many entries have one account on one side and the other on the opposite side."""
        first, second = aliased(Posting), aliased(Posting)
        return self.db.exec(
            select(func.count(func.distinct(first.transaction_id)))
            .select_from(first)
            .join(second, second.transaction_id == first.transaction_id)
            .where(
                first.user_id == self.uid,
                second.user_id == self.uid,
                first.account_id == a,
                second.account_id == b,
                first.side != second.side,
            )
        ).one()

    def category_sums(
        self, kind: str, date_from: date, date_to: date
    ) -> builtins.list[tuple[UUID, PostingSide, Decimal]]:
        """What the lines on the categories of one kind add up to in a period: (category, side, total), the root's own
        lines under the root (Uncategorised). One query."""
        ids = [c.id for c in CategoryRepository(self.db, self.uid).list() if c.kind == kind]
        statement = (
            select(Posting.account_id, Posting.side, func.sum(Posting.amount))
            .join(Transaction, Transaction.id == Posting.transaction_id)
            .where(
                Posting.user_id == self.uid,
                Transaction.date >= date_from,
                Transaction.date <= date_to,
                col(Posting.account_id).in_(ids or [UUID(int=0)]),
            )
            .group_by(col(Posting.account_id), col(Posting.side))
        )
        return [(c, s, Decimal(total)) for c, s, total in self.db.exec(statement).all()]

    def postings_for_categories(self, category_ids: builtins.list[UUID] | set[UUID]) -> builtins.list[Posting]:
        """The lines labelled with any of these categories."""
        if not category_ids:
            return []
        return builtins.list(
            self.db.exec(
                select(Posting).where(
                    Posting.user_id == self.uid, col(Posting.account_id).in_(builtins.list(category_ids))
                )
            ).all()
        )

    def contact_owned(self, transaction_ids: builtins.list[UUID], but: Collection[str] = ()) -> set[UUID]:
        """Which of these entries a contact's activity is built on (as `owned_by_contacts`, one query for many)."""
        if not transaction_ids:
            return set()
        return set(
            self.db.exec(
                select(Dealing.transaction_id).where(
                    Dealing.user_id == self.uid,
                    col(Dealing.transaction_id).in_(transaction_ids),
                    col(Dealing.purpose).not_in(["gift", *but]),
                )
            ).all()
        )

    def payee_categories(
        self, payees: builtins.list[str], leaving_out: set[UUID]
    ) -> dict[str, builtins.list[tuple[UUID, int]]]:
        """For each payee (by its lower-case name): the categories its entries' lines carry and on how many entries,
        most first, leaving out some categories (the Uncategorised ones). One query."""
        wanted = sorted({p.strip().lower() for p in payees if p.strip()})
        if not wanted:
            return {}
        name = func.lower(Transaction.payee)
        statement = (
            select(name, Posting.category_id, func.count(func.distinct(Posting.transaction_id)))
            .join(Transaction, Transaction.id == Posting.transaction_id)
            .where(
                Posting.user_id == self.uid,
                col(Posting.category_id).is_not(None),
                col(Posting.category_id).not_in(builtins.list(leaving_out) or [UUID(int=0)]),
                name.in_(wanted),
            )
            .group_by(name, col(Posting.category_id))
        )
        found: dict[str, builtins.list[tuple[UUID, int]]] = {}
        for payee, category_id, uses in self.db.exec(statement).all():
            found.setdefault(payee, []).append((category_id, int(uses)))
        for uses in found.values():
            uses.sort(key=lambda u: -u[1])
        return found

    def category_uses(self) -> dict[UUID, int]:
        """On how many entries each category is used. One query."""
        statement = (
            select(Posting.category_id, func.count(func.distinct(Posting.transaction_id)))
            .where(Posting.user_id == self.uid, col(Posting.category_id).is_not(None))
            .group_by(col(Posting.category_id))
        )
        return {category_id: int(uses) for category_id, uses in self.db.exec(statement).all()}

    def relabel_lines(
        self, transaction_id: UUID, posting_ids: builtins.list[UUID], category_id: UUID, origin: str | None
    ) -> None:
        """Give some lines of one entry another category (filing an entry that waited for one); the entry records who
        did it. Nothing is committed."""
        self.db.exec(
            update(Posting)
            .where(
                Posting.user_id == self.uid,
                Posting.transaction_id == transaction_id,
                col(Posting.id).in_(posting_ids),
            )
            .values(account_id=category_id)
        )
        self.db.exec(
            update(Transaction)
            .where(Transaction.user_id == self.uid, Transaction.id == transaction_id)
            .values(updated_via=origin)
        )
        self.db.expire_all()  # the bulk updates above changed rows the session may hold

    def labelled(self, category: UUID) -> builtins.list[UUID]:
        """The entries that have a line labelled with a category."""
        return builtins.list(
            self.db.exec(
                select(Posting.transaction_id)
                .where(Posting.user_id == self.uid, Posting.account_id == category)
                .distinct()
            ).all()
        )

    def repoint_account(
        self,
        source: UUID,
        target: UUID,
        origin: str | None,
    ) -> builtins.list[UUID]:
        """Move every posting from one account to another (a merge; a category merge too, since a category is an
        account), and remember where it went. Each entry it touches records who did it (`updated_via`). Returns the
        entries that moved. The two are on the same side of the budget's edge (AccountService.merge), so no move in the
        budget changes. Nothing is committed."""
        MergeRepository(self.db, self.uid).record(source, target)
        transaction_ids = self.transactions_touching(source)
        if not transaction_ids:
            return []
        self.db.exec(
            update(Posting).where(Posting.user_id == self.uid, Posting.account_id == source).values(account_id=target)
        )
        self.db.exec(
            update(Transaction)
            .where(Transaction.user_id == self.uid, col(Transaction.id).in_(transaction_ids))
            .values(updated_via=origin)
        )
        self.db.expire_all()  # the bulk updates above changed rows the session may hold
        return transaction_ids

    def relabel_category(self, old: UUID, new: UUID, origin: str | None) -> builtins.list[UUID]:
        """Every line on one category moves to another (a merge). Each entry records who did it.
        Returns the entries that changed. Nothing is committed."""
        return self.repoint_account(old, new, origin)

    def last_change(self) -> datetime | None:
        """When any transaction was last made or changed."""
        return self.db.exec(select(func.max(Transaction.updated)).where(Transaction.user_id == self.uid)).one()

    def count_since(self, since: datetime, leaving_out: tuple[str, ...] = ()) -> int:
        """Transactions created since a moment, not counting those made by the given origins (an import)."""
        statement = (
            select(func.count())
            .select_from(Transaction)
            .where(Transaction.user_id == self.uid, Transaction.created >= since)
        )
        for origin in leaving_out:
            statement = statement.where(or_(col(Transaction.created_via).is_(None), Transaction.created_via != origin))
        return self.db.exec(statement).one()

    def account_ids_with_postings(self) -> set[UUID]:
        return set(self.db.exec(select(Posting.account_id).where(Posting.user_id == self.uid).distinct()).all())

    def postings_for_account(self, account_id: UUID) -> builtins.list[Posting]:
        statement = select(Posting).where(
            Posting.account_id == account_id,
            Posting.user_id == self.uid,
        )
        postings = self.db.exec(statement).all()
        return postings

    def posting_facts(self, account_ids: builtins.list[UUID]):
        """What an account's running balance needs from its postings (transaction, side, amount, date, created, account): no
        payees, notes or other accounts, so a long history costs little to read."""
        if not account_ids:
            return []
        statement = (
            select(
                Posting.transaction_id,
                Posting.side,
                Posting.amount,
                Posting.posted_on,
                Transaction.date,
                Transaction.created,
                Posting.account_id,
            )
            .join(Transaction, Transaction.id == Posting.transaction_id)
            .where(
                col(Posting.account_id).in_(account_ids), Posting.user_id == self.uid, Transaction.user_id == self.uid
            )
        )
        return self.db.exec(statement).all()

    def postings_for_accounts(
        self,
        account_ids: builtins.list[UUID],
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> builtins.list[Posting]:
        if not account_ids:
            return []
        statement = select(Posting).where(
            col(Posting.account_id).in_(account_ids),
            Posting.user_id == self.uid,
        )
        if date_from is not None or date_to is not None:
            statement = statement.join(Transaction, Transaction.id == Posting.transaction_id)
            if date_from is not None:
                statement = statement.where(Transaction.date >= date_from)
            if date_to is not None:
                statement = statement.where(Transaction.date <= date_to)
        return list(
            remembered(
                self.db,
                ("postings", self.uid, tuple(account_ids), date_from, date_to),
                lambda: self.db.exec(statement).all(),
            )
        )

    def update(
        self,
        transaction_id: UUID,
        data: TransactionUpdate,
        origin: str | None = None,
        parts: Parts | None = None,
    ) -> Transaction | None:
        """Change an entry, and its move in the budget ledger with it. `parts` is its new envelope split; without one
        it keeps the one it has."""
        transaction = self.read(transaction_id)
        if not transaction:
            return None

        fields = data.model_dump(exclude_unset=True, exclude={"postings", "tags", "envelopes"})
        for key, value in fields.items():
            setattr(transaction, key, value)
        if origin is not None:
            transaction.updated_via = origin

        if data.postings is not None:
            self._replace_postings(transaction, data.postings)
        if data.tags is not None:
            self.set_tags(transaction_id, data.tags)

        self.db.add(transaction)
        self.db.flush()
        if data.postings is not None or "date" in fields or parts is not None:
            self.repost(transaction_id, parts)
        return transaction

    def replace_lines(self, transaction_id: UUID, postings: Iterable[PostingCreate], origin: str | None) -> None:
        """Make an entry's lines the given ones (splitting it across categories); the entry records who did it. The
        caller keeps debits equal to credits. Nothing is committed."""
        transaction = self.read(transaction_id)
        if transaction is None:
            raise LookupError("transaction not found")
        self._replace_postings(transaction, postings)
        transaction.updated_via = origin
        self.db.add(transaction)
        self.db.flush()
        self.repost(transaction_id)
        self.db.expire_all()

    def _replace_postings(self, transaction: Transaction, postings: Iterable[PostingCreate]) -> None:
        """Make the transaction's postings the given ones, keeping a posting's id when it lives on.

        A new posting takes over an existing one on the same account and side (then on the same
        account); what is left over is added or removed. So correcting an amount never replaces the posting.
        """
        postings = builtins.list(postings)
        targets = self._line_accounts([postings])[0]
        remaining = list(self.postings(transaction.id))
        taken: builtins.list[Posting | None] = [None] * len(postings)
        for exact in (True, False):
            for index, data in enumerate(postings):
                if taken[index] is not None:
                    continue
                for old in remaining:
                    if old.account_id == targets[index] and (not exact or old.side == data.side):
                        taken[index] = old
                        remaining.remove(old)
                        break
        if (
            remaining
        ):  # a line that only goes leaves nothing in the feed that names its entry: the entry says it changed
            transaction.updated = utc_now()
        for posting in remaining:
            self.db.delete(posting)
        for data, old, account_id in zip(postings, taken, targets, strict=True):
            if old is None:
                values = data.model_dump(exclude={"category_id", "account_id"})
                self.db.add(
                    Posting(
                        **values,
                        account_id=account_id,
                        transaction_id=transaction.id,
                        user_id=self.uid,
                        book_id=transaction.book_id,
                    )
                )
            else:
                old.account_id, old.side, old.amount, old.posted_on = (
                    account_id,
                    data.side,
                    data.amount,
                    data.posted_on,
                )
                self.db.add(old)
        self.db.flush()

    def delete(self, transaction_id: UUID, origin: str | None = None) -> Transaction | None:
        transaction = self.read(transaction_id)
        if not transaction:
            return None
        for other in self.related_to(transaction_id):  # what pointed at it is no longer related to anything
            other.related_id = None
            self.db.add(other)
        for posting in self.postings(transaction_id):
            self.db.delete(posting)
        for link in self.db.exec(  # the person a gift named
            select(Dealing).where(Dealing.user_id == self.uid, Dealing.transaction_id == transaction_id)
        ).all():
            self.db.delete(link)
        for request in self.db.exec(  # the key a phone saved it with (a later retry records it anew)
            select(Request).where(Request.user_id == self.uid, Request.transaction_id == transaction_id)
        ).all():
            self.db.delete(request)
        self.er.unpost_entries([transaction_id])  # its move in the budget: the money goes back to the envelopes
        self.set_tags(transaction_id, [])
        self.db.delete(transaction)
        self.db.flush()
        return transaction
