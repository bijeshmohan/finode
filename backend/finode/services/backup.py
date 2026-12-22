"""A complete backup of what a user has recorded, and restoring it into an empty ledger.

The ledger and CSV exports carry accounts and transactions; this one also carries everything
around them (settings, budget plan, recurring rules, account flags such as
"part of the budget" and "closed"), so it can rebuild the whole book. Left out on purpose: access tokens and
connected apps (secrets and sign-ins to set up again) and the audit history (it describes the old rows).
Restoring creates everything with new ids, all or nothing in one database transaction.
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import cast
from uuid import UUID

from pydantic import ValidationError

from ..category_icons import CHOOSABLE as CHOOSABLE_ICONS
from ..category_icons import DEFAULT as DEFAULT_ICON
from ..category_icons import TINTS
from ..clock import LAST_DAY
from ..config import settings
from ..currencies import find as find_currency
from ..limits import LimitReached, ensure_room
from ..models.account import Account
from ..models.contact import (
    Contact,
    ExpenseContribution,
    ExpenseShare,
    SharedExpense,
)
from ..models.envelope import Envelope, EnvelopeMove, EnvelopeSpend
from ..models.recurring import RecurringTransaction
from ..models.transaction import PostingSide
from ..repositories import (
    AccountRepository,
    BookRepository,
    CategoryRepository,
    ProfileRepository,
    TransactionRepository,
)
from ..repositories.contact import ContactRepository
from ..repositories.envelope import EnvelopeRepository
from ..repositories.obligation import ObligationRepository
from ..repositories.recurring import RecurringRepository
from ..repositories.shared_expense import SharedExpenseRepository
from ..repositories.transaction import NewEntry
from ..schemas.account import AccountBase, AccountType, BillRounding
from ..schemas.backup import (
    FORMAT,
    READS,
    VERSION,
    BackupAccount,
    BackupBook,
    BackupCategory,
    BackupContact,
    BackupContribution,
    BackupEnvelope,
    BackupEnvelopeMove,
    BackupEnvelopePart,
    BackupFile,
    BackupObligation,
    BackupPartyTransaction,
    BackupPosting,
    BackupProfile,
    BackupRecurring,
    BackupRecurringPosting,
    BackupSettlement,
    BackupShare,
    BackupSharedExpense,
    BackupTransaction,
    RestoreSummary,
)
from ..schemas.transaction import PostingCreate, TransactionCreate
from ..tags import clean_names, split_note
from .account import OPENING_BALANCES_ACCOUNT_NAME, AccountService
from .account_types import TYPE_NAMES, TYPE_ROOTS, type_key, type_order
from .cash_flow import CashFlowConversion
from .category import CategoryService
from .envelope_split import spends_from_categories
from .flatten import flat_category_names

ROOTS = ("Assets", "Liabilities", "Equity", "Income", "Expenses")

# How deep an older file's accounts could go (a root, a group or type, an account): a restore flattens them.
OLDEST_DEPTH = 2


# The note on a fill that came from the old monthly plan (as migration a8c0e2f4b6d9 writes it).
PLAN_NOTE = "From the monthly budget"


class BackupService:
    def __init__(
        self,
        accounts: AccountService,
        ar: AccountRepository,
        tr: TransactionRepository,
        pr: ProfileRepository,
        rr: RecurringRepository,
    ):
        self.accounts = accounts
        self.ar = ar
        self.tr = tr
        self.pr = pr
        self.rr = rr
        self.books = BookRepository(tr.db, tr.uid)
        self.cr = CategoryRepository(tr.db, tr.uid)
        self.er = EnvelopeRepository(tr.db, tr.uid)
        self.contacts = ContactRepository(tr.db, tr.uid)
        self.obligations = ObligationRepository(tr.db, tr.uid)
        self.expenses = SharedExpenseRepository(tr.db, tr.uid)

    # ---- backing up ------------------------------------------------------------------------------

    def export(self) -> dict:
        profile = self.pr.get_or_create()
        every = self.accounts.ensure_roots()
        own_book = self.books.read()  # made with the roots
        # A type's parent (Assets › Cash) is finode's, not the person's: the file leaves it out and names each account's
        # root as its parent, as files have since version 7; a restore puts the account back under its type's parent.
        parents = {a.id: a.parent_id for a in every if a.system_key is not None}
        # A person's accounts are written under their root, as files have always had them, and the account named after the
        # person that holds them is left out: a restore makes them all again with the contact.
        links = self.contacts.links()
        holders = {k.account_id: k.role for k in links if k.role in ("assets", "liabilities")}
        named = {c.id: c.name for c in self.contacts.list()}
        # each written under the person's name (what files have always called them)
        person_names = {
            k.account_id: named[k.contact_id] + (" (outside)" if k.role.endswith("_outside") else "")
            for k in links
            if k.account_id not in holders
        }
        roots = {a.name: a.id for a in every if a.parent_id is None}
        for holder, role in holders.items():
            parents[holder] = roots[role.capitalize()]
        accounts = [a for a in every if a.id not in parents]
        # A category is an account, written apart in `categories` (version 10): a line on one names its root and it.
        leaves = {c.id for c in self.cr.list() if c.system_key is None}

        def book(account_id: UUID) -> tuple[UUID, UUID | None]:
            account, category = self.cr.present(account_id)
            return account, category if category in leaves else None

        postings: dict[UUID, list] = {}
        for p in sorted(self.tr.all_postings(), key=lambda p: (p.side != PostingSide.DEBIT, p.created)):
            postings.setdefault(p.transaction_id, []).append(p)
        recurring_rows = self.rr.postings()
        tags = self.tr.all_tag_map()
        split: dict[UUID, list[BackupEnvelopePart]] = {}
        for spend in self.er.all_spends():
            split.setdefault(spend.transaction_id, []).append(
                BackupEnvelopePart(envelope=spend.envelope_id, amount=spend.amount)
            )
        file = BackupFile(
            format=FORMAT,
            version=VERSION,
            exported_at=datetime.now(UTC),
            profile=BackupProfile(
                first_name=profile.first_name,
                last_name=profile.last_name,
                default_currency=profile.currency,
                account_type_order=type_order(profile.account_type_order),
            ),
            book=BackupBook(name=own_book.name) if own_book is not None else None,
            accounts=[
                BackupAccount(
                    id=a.id,
                    parent_id=parents.get(a.parent_id, a.parent_id) if a.parent_id is not None else None,
                    name=person_names.get(a.id, a.name),
                    details=a.details,
                    closed_on=a.closed_on,
                    statement_day=a.statement_day,
                    due_day=a.due_day,
                    bill_rounding=cast(BillRounding, a.bill_rounding),
                    # A person's account is written without its type (the file's contacts say whose it is).
                    type=cast(AccountType | None, type_key(a)),
                    pinned=a.pinned,
                )
                for a in accounts
                if a.id not in leaves
            ],
            categories=[
                BackupCategory(
                    id=c.id,
                    name=c.name,
                    kind=c.kind,
                    details=c.details,
                    closed_on=c.closed_on,
                    icon=c.icon,
                    tint=c.tint,
                )
                for c in sorted(self.cr.list(), key=lambda c: (c.kind, c.name.lower()))
                if c.system_key is None
            ],
            contacts=self._export_contacts(),
            **self._export_party(),
            transactions=[
                BackupTransaction(
                    id=t.id,
                    date=t.date,
                    payee=t.payee,
                    comment=t.comment,
                    created_via=t.created_via,
                    updated_via=t.updated_via,
                    recurring_id=t.recurring_id,
                    recurring_date=t.recurring_date,
                    related_id=t.related_id,
                    tags=tags.get(t.id, []),
                    source=t.source,
                    external_id=t.external_id,
                    source_url=t.source_url,
                    postings=[
                        BackupPosting(
                            account=book(p.account_id)[0],
                            side=p.side,
                            amount=p.amount,
                            category=book(p.account_id)[1],
                            posted_on=p.posted_on,
                        )
                        for p in postings.get(t.id, [])
                    ],
                    envelopes=split.get(t.id, []),
                )
                for t in sorted(self.tr.list(), key=lambda t: (t.date, t.created))
            ],
            recurring=[
                BackupRecurring(
                    id=r.id,
                    from_account=book(r.from_account_id)[0] if r.from_account_id else None,
                    to_account=book(r.to_account_id)[0] if r.to_account_id else None,
                    amount=r.amount,
                    category=next((book(a)[1] for a in (r.to_account_id, r.from_account_id) if a and book(a)[1]), None),
                    postings=[
                        BackupRecurringPosting(
                            account=book(p.account_id)[0],
                            side=PostingSide(p.side),
                            amount=p.amount,
                            category=book(p.account_id)[1],
                        )
                        for p in recurring_rows.get(r.id, [])
                    ],
                    payee=r.payee,
                    comment=r.comment,
                    tags=list(r.tags or []),
                    frequency=r.frequency,
                    every=r.every,
                    start_date=r.start_date,
                    end_date=r.end_date,
                    next_date=r.next_date,
                    last_date=r.last_date,
                    skipped_date=r.skipped_date,
                    active=r.active,
                    last_error=r.last_error,
                )
                for r in self.rr.list()
            ],
            # The monthly plan is gone (2026-12-19): its rows are envelope fills now. Kept empty for older readers.
            allocations=[],
            envelopes=[
                BackupEnvelope(id=e.id, name=e.name, details=e.details, icon=e.icon, tint=e.tint, closed_on=e.closed_on)
                for e in self.er.envelopes()
            ],
            envelope_moves=[
                BackupEnvelopeMove(
                    date=m.date,
                    from_envelope_id=m.from_envelope_id,
                    to_envelope_id=m.to_envelope_id,
                    amount=m.amount,
                    note=m.note,
                )
                for m in self.er.list()
            ],
        )
        return file.model_dump(mode="json")

    def _export_contacts(self) -> list[BackupContact]:
        accounts = {(k.contact_id, k.role): k.account_id for k in self.contacts.links()}

        return [
            BackupContact(
                id=c.id,
                name=c.name,
                email=c.email,
                phone=c.phone,
                notes=c.notes,
                archived_at=c.archived_at,
                receivable_account=accounts[c.id, "receivable"],
                payable_account=accounts[c.id, "payable"],
                receivable_outside_account=accounts.get((c.id, "receivable_outside")),
                payable_outside_account=accounts.get((c.id, "payable_outside")),
            )
            for c in sorted(self.contacts.list(), key=lambda c: c.name.casefold())
        ]

    def _export_party(self) -> dict:
        """What contacts did: activity, what is owed, settlements and shared expenses."""
        obligations = self.obligations.obligations()
        expenses = self.expenses.list()
        ids = [e.id for e in expenses]
        shares, paid = self.expenses.shares_for(ids), self.expenses.contributions_for(ids)  # two reads for them all
        return {
            "party_transactions": [
                BackupPartyTransaction(
                    contact=r.contact_id, transaction=r.transaction_id, purpose=r.purpose, direction=r.direction
                )
                for r in sorted(self.obligations.party_rows(), key=lambda r: (str(r.transaction_id), str(r.contact_id)))
            ],
            "obligations": [
                BackupObligation(
                    id=o.id,
                    contact=o.contact_id,
                    transaction=o.source_transaction_id,
                    source_type=o.source_type,
                    direction=o.direction,
                    amount=o.original_amount,
                    outside=o.outside,
                )
                for o in obligations
            ],
            "settlements": [
                BackupSettlement(obligation=r.obligation_id, transaction=r.settlement_transaction_id, amount=r.amount)
                for r in self.obligations.settlements()
            ],
            "shared_expenses": [
                BackupSharedExpense(
                    id=e.id,
                    transaction=e.transaction_id,
                    description=e.description,
                    date=e.date,
                    total_amount=e.total_amount,
                    category=e.category_id,
                    split_method=e.split_method,
                    status=e.status,
                    shares=[
                        BackupShare(
                            contact=s.contact_id,
                            is_self=s.is_self,
                            share_amount=s.share_amount,
                            share_value=s.share_value,
                        )
                        for s in shares[e.id]
                    ],
                    contributions=[
                        BackupContribution(
                            contact=c.contact_id, is_self=c.is_self, account=c.account_id, amount=c.amount
                        )
                        for c in paid[e.id]
                    ],
                )
                for e in expenses
            ],
        }

    # ---- restoring -------------------------------------------------------------------------------

    def can_restore(self) -> bool:
        """Only an empty ledger can be restored into: nothing recorded, no accounts of the user's own."""
        accounts = self.accounts.ensure_roots()
        own = [
            a
            for a in accounts
            if a.parent_id is not None and a.system_key is None and not self.accounts.is_opening_balances(a, accounts)
        ]
        return (
            not own
            and not any(c.system_key is None for c in self.cr.list())
            and not self.tr.account_ids_with_postings()
            and not self.rr.list()
            and not self.er.list()
            and not self.er.envelopes()
        )

    def restore(self, raw: dict, dry_run: bool = False) -> RestoreSummary:
        summary = RestoreSummary()
        try:
            file = BackupFile.model_validate(raw)
        except ValidationError as e:
            summary.errors = [f"{'.'.join(str(part) for part in err['loc'])}: {err['msg']}" for err in e.errors()[:8]]
            return summary
        if file.format != FORMAT:
            summary.errors = ["this is not a finode backup file."]
            return summary
        if file.version not in READS:
            summary.errors = [
                f"this backup is version {file.version}; this finode reads versions {', '.join(map(str, READS))}."
            ]
            return summary
        if not self.can_restore():
            summary.errors = [
                "a backup can only be restored into an empty ledger: you already have accounts, transactions, "
                "recurring transactions or a budget."
            ]
            return summary
        if file.version < 3:  # tags used to be #words in the note: they become tags, as in the migration
            for t in file.transactions:
                if not t.tags:
                    t.comment, t.tags = split_note(t.comment)
        self._upgrade(file)
        self._envelopes_apart(file)
        self._check(file, summary)
        for room in (
            lambda: ensure_room(len(file.accounts), settings.max_accounts, "accounts"),
            lambda: ensure_room(len(file.categories), settings.max_categories, "categories"),
            lambda: ensure_room(len(file.contacts), settings.max_contacts, "contacts"),
            lambda: ensure_room(len(file.transactions), settings.max_transactions, "transactions"),
            lambda: ensure_room(len({n for t in file.transactions for n in t.tags}), settings.max_tags, "tags"),
        ):
            try:
                room()
            except LimitReached as e:
                summary.errors.append(f"this backup is bigger than your limits allow: {e}")
        summary.accounts = sum(1 for a in file.accounts if a.parent_id is not None)
        summary.categories = len(file.categories)
        summary.contacts = len(file.contacts)
        summary.shared_expenses = len(file.shared_expenses)
        summary.transactions = len(file.transactions)
        summary.recurring = len(file.recurring)
        summary.allocations = len(self._spending_plan(file))
        summary.envelopes = len(file.envelopes)
        summary.envelope_moves = len(file.envelope_moves)
        summary.tags = len({n for t in file.transactions for n in t.tags})
        if file.transactions:
            summary.date_from = min(t.date for t in file.transactions)
            summary.date_to = max(t.date for t in file.transactions)
        if summary.errors or dry_run:
            return summary
        self._apply(file)
        return summary

    @staticmethod
    def _envelopes_apart(file: BackupFile) -> None:
        """A file from before version 9 had its envelopes as spending categories: each one (a group of subcategories
        aside) becomes an envelope with the same id, which the file's moves and plan rows already name. Its split is
        worked out from its category lines once the books are made (`_apply`). A file that already lists envelopes
        (one edited by hand to an older version) keeps them."""
        if file.version >= 9 or file.envelopes:
            return
        groups = {c.parent_id for c in file.categories if c.parent_id is not None}
        file.envelopes = [
            BackupEnvelope(id=c.id, name=c.name, details=c.details, icon=c.icon, tint=c.tint, closed_on=c.closed_on)
            for c in file.categories
            if c.kind == "expense" and not c.system_key and c.id not in groups
        ]

    @staticmethod
    def _upgrade(file: BackupFile) -> None:
        """A file from before version 5 kept categories as Income and Expenses accounts (with the same ids). Make them
        categories: the accounts go, a line on one posts to Expenses or Income with the category on it, and the
        rules and plan rows (which already named the category by that id) follow."""
        if file.version >= 5 or file.categories:
            return
        by_id = {a.id: a for a in file.accounts}

        def root_of(account: BackupAccount) -> BackupAccount | None:
            seen: set[UUID] = set()
            while account.parent_id is not None and account.id not in seen and account.parent_id in by_id:
                seen.add(account.id)
                account = by_id[account.parent_id]
            return account if account.parent_id is None else None

        roots = {a.name: a.id for a in file.accounts if a.parent_id is None}
        books: dict[UUID, tuple[BackupAccount, str]] = {}
        for a in file.accounts:
            top = root_of(a)
            if a.parent_id is not None and top is not None and top.name in ("Expenses", "Income"):
                books[a.id] = (a, top.name)
        file.categories = [
            BackupCategory(
                id=a.id,
                name=a.name,
                kind="expense" if top == "Expenses" else "income",
                parent_id=a.parent_id if a.parent_id in books else None,
                details=a.details,
                closed_on=a.closed_on,
                system_key=a.category_key,
            )
            for a, top in books.values()
        ]
        file.accounts = [a for a in file.accounts if a.id not in books]

        def place(account: UUID | None, category: UUID | None) -> tuple[UUID | None, UUID | None]:
            if account in books:
                return roots[books[account][1]], category or account
            return account, category

        for t in file.transactions:
            for p in t.postings:
                placed = place(p.account, p.category)
                p.account, p.category = cast(UUID, placed[0]), placed[1]
        for r in file.recurring:
            r.from_account, from_category = place(r.from_account, None)
            r.to_account, to_category = place(r.to_account, None)
            if from_category or to_category:
                r.category = r.category or to_category or from_category
            for p in r.postings:
                placed = place(p.account, p.category)
                p.account, p.category = cast(UUID, placed[0]), placed[1]

    def _check(self, file: BackupFile, summary: RestoreSummary) -> None:
        errors = summary.errors
        currency = find_currency(file.profile.default_currency)
        if currency is None:
            errors.append(f"the currency {file.profile.default_currency} is not one finode knows.")
            return
        if file.commodities or file.prices:
            errors.append(
                "this backup has assets or prices of its own, which finode no longer keeps: it keeps everything in one currency."
            )
        for number, t in enumerate(file.transactions, start=1):
            try:
                t.tags = clean_names(t.tags, older=True)
            except ValueError as e:
                errors.append(f"transaction {number}: {e}")
                break
        other = lambda code: code is not None and code.upper() != currency.code  # noqa: E731

        accounts = {a.id: a for a in file.accounts}
        if len(accounts) != len(file.accounts):
            errors.append("an account id appears twice.")
        for a in file.accounts:
            if a.parent_id is None and a.name not in ROOTS:
                errors.append(f"top-level account '{a.name}' is not one of {', '.join(ROOTS)}.")
            if a.parent_id is not None and a.parent_id not in accounts:
                errors.append(f"account '{a.name}' has a parent that is not in the file.")
            if other(a.commodity):
                errors.append(
                    f"account '{a.name}' holds {a.commodity}, but finode keeps one currency ({currency.code})."
                )
            if ":" in a.name:
                errors.append(f"account name '{a.name}' contains ':'.")
        if errors:
            return
        # a chain that never reaches a top-level account is a cycle
        if any(self._depth(a, accounts) is None for a in file.accounts):
            errors.append("the accounts contain a cycle.")
            return
        misplaced = []
        for a in file.accounts:
            parent = accounts.get(a.parent_id) if a.parent_id is not None else None
            if a.type is not None and (
                parent is None or parent.parent_id is not None or parent.name != TYPE_ROOTS[a.type]
            ):
                where = f"{parent.name}:{a.name}" if parent is not None else a.name
                misplaced.append(f"'{where}' cannot be a {TYPE_NAMES[a.type]}")
        if misplaced:
            errors.append(f"an account's type must fit the root it sits under: {'; '.join(misplaced)}.")
            return
        too_deep = [a.name for a in file.accounts if (self._depth(a, accounts) or 0) > OLDEST_DEPTH]
        if too_deep:
            errors.append(
                f"accounts sit straight under their root (an older file's went at most {OLDEST_DEPTH} levels deep), "
                f"but {', '.join(too_deep[:3])}{' and more' if len(too_deep) > 3 else ''} go deeper: flatten them first."
            )
            return
        category_ids = {c.id for c in file.categories}
        for a in file.accounts:
            if a.parent_id is not None and accounts[a.parent_id].name in ("Expenses", "Income"):
                errors.append(f"'{a.name}' is an account under {accounts[a.parent_id].name}: those hold categories.")
                return
        postable = {a.id for a in file.accounts if a.parent_id is not None}
        postable |= {a.id for a in file.accounts if a.parent_id is None and a.name in ("Expenses", "Income")}
        self._check_categories(file, accounts, errors)
        self._check_contacts(file, accounts, errors)
        self._check_party(file, errors)
        rules = {r.id for r in file.recurring}
        references: set[tuple[str, str]] = set()
        for t in file.transactions:
            label = f"the transaction of {t.date} ({t.payee or 'no payee'})"
            if t.external_id and t.external_id.strip():
                key = ((t.source or "").strip().lower(), t.external_id.strip())
                if not key[0]:
                    errors.append(f"{label} has a reference but no source.")
                elif key in references:
                    errors.append(f"{label} uses the reference '{key[1]}' of source '{key[0]}' that another entry has.")
                references.add(key)
            if other(t.currency):
                errors.append(f"{label} is in {t.currency}, but finode keeps one currency ({currency.code}).")
            if len(t.postings) < 2:
                errors.append(f"{label} has fewer than two postings.")
            if any(p.account not in postable for p in t.postings):
                errors.append(f"{label} uses an account that is not in the file.")
            if any(p.amount <= 0 for p in t.postings):
                errors.append(f"{label} has a posting that is not positive.")
            if any(p.value is not None and p.value != p.amount for p in t.postings):
                errors.append(f"{label} converts between currencies, but finode keeps one currency ({currency.code}).")
            debit = sum((p.amount for p in t.postings if p.side == PostingSide.DEBIT), Decimal(0))
            credit = sum((p.amount for p in t.postings if p.side == PostingSide.CREDIT), Decimal(0))
            if debit != credit:
                errors.append(f"{label} does not balance (debits {debit:f}, credits {credit:f}).")
            if t.recurring_id is not None and t.recurring_id not in rules:
                errors.append(f"{label} points to a recurring rule that is not in the file.")
            if len(errors) > 20:
                break
        for r in file.recurring:
            used = [r.from_account, r.to_account, *(p.account for p in r.postings)]
            if any(a is not None and a not in postable for a in used):
                errors.append(f"a recurring transaction ({r.payee or r.id}) uses an account that is not in the file.")
            if (
                r.received_amount is not None
                or other(r.currency)
                or any(p.value is not None and p.value != p.amount for p in r.postings)
            ):
                errors.append(f"a recurring transaction ({r.payee or r.id}) converts between currencies.")
            if not r.postings and None in (r.from_account, r.to_account, r.amount):
                errors.append(
                    f"a recurring transaction ({r.payee or r.id}) has neither from, to and amount nor postings."
                )
        envelope_ids = {e.id for e in file.envelopes}
        if len(envelope_ids) != len(file.envelopes):
            errors.append("two envelopes in the file have the same id.")
        for move in file.envelope_moves:
            sides = [i for i in (move.from_envelope_id, move.to_envelope_id) if i is not None]
            if not sides or move.from_envelope_id == move.to_envelope_id or move.amount <= 0:
                errors.append("an envelope move has no envelope, the same one on both sides or no amount.")
                break
            if any(i not in envelope_ids for i in sides):
                errors.append("an envelope move refers to an envelope that is not in the file.")
                break
        for t in file.transactions:
            if any(part.envelope not in envelope_ids or part.amount == 0 for part in t.envelopes):
                errors.append(f"an entry ({t.payee or t.id}) is split into an envelope that is not in the file.")
                break
        for row in file.allocations:
            # (plan rows of a fund or an income account, from when the Plan had Build and Earn, are read and dropped)
            if row.category_id not in category_ids and row.category_id not in accounts:
                errors.append("a budget entry refers to a category that is not in the file.")
                break

    @staticmethod
    def _check_contacts(file: BackupFile, accounts: dict[UUID, BackupAccount], errors: list[str]) -> None:
        """Each contact has its own two accounts, an asset and a liability, and names are unique."""
        if not file.contacts:
            return

        def root(account: BackupAccount) -> str | None:
            seen: set[UUID] = set()
            while account.parent_id is not None and account.id not in seen:
                seen.add(account.id)
                account = accounts[account.parent_id]
            return account.name if account.parent_id is None else None

        names: set[str] = set()
        used: set[UUID] = set()
        for c in file.contacts:
            if not c.name.strip() or len(c.name) > 30 or ":" in c.name or c.name.casefold() in names:
                errors.append(f"contact '{c.name}' has no usable name, or the name appears twice.")
            names.add(c.name.casefold())
            for ident, wanted in (
                (c.receivable_account, "Assets"),
                (c.payable_account, "Liabilities"),
                (c.receivable_outside_account, "Assets"),
                (c.payable_outside_account, "Liabilities"),
            ):
                if (
                    ident is None
                    and wanted
                    and (c.receivable_outside_account, c.payable_outside_account) == (None, None)
                ):
                    continue  # a file from before people had accounts outside the budget
                account = accounts.get(ident) if ident is not None else None
                if account is None or ident is None or root(account) != wanted or ident in used:
                    errors.append(f"contact '{c.name}' needs its own account under {wanted}, and it is missing.")
                if ident is not None:
                    used.add(ident)
            if len(errors) > 20:
                return

    @staticmethod
    def _check_party(file: BackupFile, errors: list[str]) -> None:
        """What contacts did refers only to the file's own contacts, entries and obligations, and nothing is settled
        beyond what was owed."""
        if errors or not (file.party_transactions or file.obligations or file.settlements or file.shared_expenses):
            return
        contacts = {c.id for c in file.contacts}
        entries = {t.id for t in file.transactions}
        accounts = {a.id for a in file.accounts}
        categories = {c.id for c in file.categories}
        owed = {o.id: o for o in file.obligations}
        for r in file.party_transactions:
            if r.contact not in contacts or r.transaction not in entries:
                errors.append("a contact's activity refers to a contact or an entry that is not in the file.")
                return
        for o in file.obligations:
            if o.contact not in contacts or o.transaction not in entries or o.amount <= 0:
                errors.append("an obligation refers to a contact or an entry that is not in the file.")
                return
        if len(owed) != len(file.obligations):
            errors.append("an obligation id appears twice.")
            return
        settled: dict[UUID, Decimal] = {}
        for r in file.settlements:
            if r.obligation not in owed or r.transaction not in entries or r.amount <= 0:
                errors.append("a settlement refers to an obligation or an entry that is not in the file.")
                return
            settled[r.obligation] = settled.get(r.obligation, Decimal(0)) + r.amount
        if any(total > owed[i].amount for i, total in settled.items()):
            errors.append("a settlement clears more than was owed.")
            return
        for e in file.shared_expenses:
            people = [(s.contact, s.is_self) for s in e.shares]
            paid = [(c.contact, c.is_self, c.account) for c in e.contributions]
            if (
                (e.status == "confirmed") != (e.transaction is not None)
                or (e.transaction is not None and e.transaction not in entries)
                or (e.category is not None and e.category not in categories)
                or any((c is None) != self_ or (c is not None and c not in contacts) for c, self_ in people)
                or len(set(people)) != len(people)
                or any(
                    (c is None) != self_
                    or (account is None) == self_
                    or (account is not None and account not in accounts)
                    for c, self_, account in paid
                )
            ):
                errors.append(f"the shared expense '{e.description}' is not sound.")
                return

    @staticmethod
    def _check_categories(file: BackupFile, accounts: dict[UUID, BackupAccount], errors: list[str]) -> None:
        """The categories are sound (an older file's at most two levels, one kind in a group, names unique in a place;
        a restore flattens them) and a category on a line
        (or a rule) is one of the file's and fits the line: spending on Expenses or a payment out of the budget, earning
        on Income, nothing on Equity."""
        cats = {c.id: c for c in file.categories}
        if len(cats) != len(file.categories):
            errors.append("a category id appears twice.")
            return
        names: set[tuple[str, UUID | None, str]] = set()
        for c in file.categories:
            parent = cats.get(c.parent_id) if c.parent_id else None
            if c.kind not in ("expense", "income"):
                errors.append(f"category '{c.name}' is neither spending nor earning.")
            elif c.parent_id is not None and (parent is None or parent.parent_id is not None or parent.kind != c.kind):
                errors.append(
                    f"category '{c.name}' is inside a category that is missing, of the other kind, or too deep: "
                    "categories can be at most 2 levels deep (a category and a subcategory)."
                )
            elif not c.name.strip() or len(c.name) > 40:
                errors.append("a category has no name, or a name that is too long.")
            elif c.icon is not None and c.system_key is None and c.icon not in CHOOSABLE_ICONS:
                errors.append(f"category '{c.name}': '{c.icon}' is not one of finode's category icons.")
            elif (c.kind, c.parent_id, c.name.casefold()) in names:
                errors.append(f"category '{c.name}' appears twice in the same place.")
            names.add((c.kind, c.parent_id, c.name.casefold()))
            if errors:
                return

        def root(account: BackupAccount) -> str | None:
            seen: set[UUID] = set()
            while account.parent_id is not None and account.id not in seen:
                seen.add(account.id)
                account = accounts[account.parent_id]
            return account.name if account.parent_id is None else None

        lines: list[tuple[str, UUID | None, UUID | None]] = [
            (f"the transaction of {t.date}", p.account, p.category) for t in file.transactions for p in t.postings
        ]
        for r in file.recurring:
            lines += [(f"a recurring transaction ({r.payee or r.id})", p.account, p.category) for p in r.postings]
            if r.category is not None:
                lines.append((f"a recurring transaction ({r.payee or r.id})", None, r.category))
        for label, account, category in lines:
            if category is None:
                continue
            kind = cats[category].kind if category in cats else None
            where = root(accounts[account]) if account in accounts else None
            if kind is None:
                errors.append(f"{label} uses a category that is not in the file.")
            elif (where == "Expenses" and kind != "expense") or (where == "Income" and kind != "income"):
                errors.append(f"{label} puts an {kind} category on a line to {where}.")
            elif where == "Equity":
                errors.append(f"{label} puts a category on a line to an equity account.")
            elif where in ("Assets", "Liabilities") and kind != "expense":
                errors.append(f"{label} puts an income category on a line to a balance-sheet account.")
            if len(errors) > 20:
                return

    @staticmethod
    def _categories_in_use(file: BackupFile) -> set[UUID]:
        """Every category the file's lines, rules, budget rows and shared expenses name."""
        used = {p.category for t in file.transactions for p in t.postings if p.category}
        used |= {r.category for r in file.recurring if r.category}
        used |= {p.category for r in file.recurring for p in r.postings if p.category}
        used |= {a.category_id for a in file.allocations}
        used |= {e.category for e in file.shared_expenses if e.category}
        return used

    def _split_from_categories(self, envelope_of: dict[UUID, UUID]) -> None:
        """Each restored entry's envelope split as the envelopes counted its category lines before 2026-12-19
        (services/envelope_split.spends_from_categories)."""
        moves = self.er.list()
        started = min((m.date for m in moves), default=None)
        rows = self.tr.posting_rows(LAST_DAY)
        places = self.accounts.currency().decimals
        found = spends_from_categories(list(rows), self.ar.list(), envelope_of, started, places)
        self.er.add_spends(
            [
                EnvelopeSpend(user_id=self.er.uid, transaction_id=t, envelope_id=e, amount=amount)
                for (t, e), amount in found.items()
            ]
        )

    @staticmethod
    def _spending_plan(file: BackupFile) -> list:
        """The plan rows that belong to spending categories (a file from when the Plan had Build and Earn also carries
        rows for funds, loans and income accounts, which the budget no longer has: they are not categories)."""
        spending = {c.id for c in file.categories if c.kind == "expense"}
        return [r for r in file.allocations if r.category_id in spending]

    @staticmethod
    def _depth(account: BackupAccount, accounts: dict[UUID, BackupAccount]) -> int | None:
        depth, current, seen = 0, account, set()
        while current.parent_id is not None:
            if current.id in seen:
                return None
            seen.add(current.id)
            current = accounts[current.parent_id]
            depth += 1
        return depth

    def _apply_party(
        self,
        file: BackupFile,
        contact_ids: dict[UUID, UUID],
        made: dict[UUID, UUID],
        ids: dict[UUID, UUID],
        cats: dict[UUID, UUID],
    ) -> None:
        """What contacts did, on the new ids (their entries have just been made)."""
        db = self.tr.db
        for r in file.party_transactions:
            self.obligations.add_party(contact_ids[r.contact], made[r.transaction], r.purpose, r.direction)
        owed: dict[UUID, UUID] = {}
        for o in file.obligations:
            owed[o.id] = self.obligations.add_obligation(
                contact_ids[o.contact], made[o.transaction], o.source_type, o.direction, o.amount, outside=o.outside
            ).id
        for r in file.settlements:
            self.obligations.add_settlement(owed[r.obligation], made[r.transaction], r.amount)
        for e in file.shared_expenses:
            expense = self.expenses.add(
                SharedExpense(
                    user_id=self.expenses.uid,
                    transaction_id=made[e.transaction] if e.transaction else None,
                    description=e.description,
                    date=e.date,
                    total_amount=e.total_amount,
                    category_id=cats.get(e.category) if e.category else None,
                    split_method=e.split_method,
                    status=e.status,
                )
            )
            for s in e.shares:
                db.add(
                    ExpenseShare(
                        user_id=self.expenses.uid,
                        shared_expense_id=expense.id,
                        contact_id=contact_ids[s.contact] if s.contact else None,
                        is_self=s.is_self,
                        share_amount=s.share_amount,
                        share_value=s.share_value,
                    )
                )
            for c in e.contributions:
                db.add(
                    ExpenseContribution(
                        user_id=self.expenses.uid,
                        shared_expense_id=expense.id,
                        contact_id=contact_ids[c.contact] if c.contact else None,
                        is_self=c.is_self,
                        account_id=ids[c.account] if c.account else None,
                        amount=c.amount,
                    )
                )
        db.flush()

    def _apply(self, file: BackupFile) -> None:
        db = self.tr.db
        try:
            profile = self.pr.get_or_create()
            fields = file.profile
            profile.first_name, profile.last_name = fields.first_name, fields.last_name
            currency = find_currency(fields.default_currency)
            if currency is None:
                raise ValueError(f"unknown currency '{fields.default_currency}'!")
            profile.currency = currency.code
            profile.account_type_order = ",".join(type_order(",".join(fields.account_type_order or [])))
            db.add(profile)
            self.accounts.reset_defaults()

            every = self.accounts.ensure_roots()
            own_book = self.books.read()
            if file.book is not None and own_book is not None:
                own_book.name = file.book.name
                db.add(own_book)
            roots = {a.name: a for a in every if a.parent_id is None}
            type_parents = {a.system_key: a.id for a in every if a.system_key is not None}
            by_old = {a.id: a for a in file.accounts}
            # A person's accounts are made again with the contact, under Contacts › the person (whatever an older file
            # called them: "Due from Anu" straight under Assets), and the file's ones stand for them.
            people_roles = {
                account: role
                for c in file.contacts
                for account, role in (
                    (c.receivable_account, "receivable"),
                    (c.payable_account, "payable"),
                    (c.receivable_outside_account, "receivable_outside"),
                    (c.payable_outside_account, "payable_outside"),
                )
                if account is not None
            }
            ids: dict[UUID, UUID] = {}
            for a in file.accounts:
                if a.parent_id is None:
                    ids[a.id] = roots[a.name].id
            opening = None
            closed: list[tuple[Account, date]] = []
            for a in sorted(file.accounts, key=lambda a: self._depth(a, by_old) or 0):
                if a.parent_id is None:
                    continue
                if (
                    a.name == OPENING_BALANCES_ACCOUNT_NAME
                    and by_old[a.parent_id].name == "Equity"
                    and by_old[a.parent_id].parent_id is None
                ):
                    opening = opening or self.accounts.opening_balances_account()
                    ids[a.id] = opening.id
                    continue
                if a.id in people_roles:
                    continue
                created = self.ar.create(
                    AccountBase(
                        name=a.name,
                        details=a.details,
                        # an account of a type goes under that type's parent; the file names its root
                        parent_id=type_parents[a.type] if a.type is not None else ids[a.parent_id],
                        statement_day=a.statement_day,
                        due_day=a.due_day,
                        bill_rounding=a.bill_rounding,
                        type=a.type,
                    ),
                    pinned=a.pinned,
                )
                ids[a.id] = created.id
                if a.closed_on is not None:
                    closed.append((created, a.closed_on))
            for account, day in closed:  # after they are all made: a closed group can still be given its accounts
                account.closed_on = day
                db.add(account)
            db.flush()
            contact_ids: dict[UUID, UUID] = {}
            for c in file.contacts:
                contact = self.contacts.add(
                    Contact(
                        user_id=self.contacts.uid,
                        name=c.name,
                        email=c.email,
                        phone=c.phone,
                        notes=c.notes,
                        archived_at=c.archived_at,
                    )
                )
                contact_ids[c.id] = contact.id
                made_for = self.accounts.create_contact_accounts(c.name)
                for role, account_id in made_for.items():
                    self.contacts.link(contact.id, account_id, role)
                for old, role in (
                    (c.receivable_account, "receivable"),
                    (c.payable_account, "payable"),
                    (c.receivable_outside_account, "receivable_outside"),
                    (c.payable_outside_account, "payable_outside"),
                ):
                    if old is not None:
                        ids[old] = made_for[role]
            # Categories, one flat list: an older file's subcategories become categories and its empty groups go
            # (services/flatten.py).
            names, dropped = flat_category_names(
                [(c.id, c.name, c.kind, c.parent_id) for c in file.categories], self._categories_in_use(file)
            )
            cats: dict[UUID, UUID] = {}
            roots_by_kind = self.cr.roots()
            for c in file.categories:
                if c.id in dropped:
                    continue
                if c.system_key:  # an older file's built-in Uncategorised: its lines stay on the root
                    cats[c.id] = roots_by_kind[c.kind]
                    continue
                made_category = self.cr.add(
                    names[c.id],
                    c.kind,
                    c.icon or DEFAULT_ICON,
                    c.tint if c.tint in TINTS else None,
                    c.details,
                )
                made_category.closed_on = c.closed_on
                cats[c.id] = made_category.id
            db.flush()

            rules: dict[UUID, UUID] = {}
            for r in file.recurring:
                category = cats.get(r.category) if r.category else None
                rule = RecurringTransaction(
                    user_id=self.rr.uid,
                    from_account_id=self.cr.target(ids.get(r.from_account), category) if r.from_account else None,
                    to_account_id=self.cr.target(ids.get(r.to_account), category) if r.to_account else None,
                    amount=r.amount,
                    payee=r.payee,
                    comment=r.comment,
                    tags=clean_names(r.tags, older=True),
                    frequency=r.frequency,
                    every=r.every,
                    start_date=r.start_date,
                    end_date=r.end_date,
                    next_date=r.next_date,
                    last_date=r.last_date,
                    skipped_date=r.skipped_date,
                    active=r.active,
                    last_error=r.last_error,
                )
                self.rr.add(rule)
                self.rr.set_postings(
                    rule.id,
                    [
                        {
                            "account_id": self.cr.target(ids[p.account], cats.get(p.category) if p.category else None),
                            "side": p.side.value,
                            "amount": p.amount,
                        }
                        for p in r.postings
                    ],
                )
                rules[r.id] = rule.id

            # Every entry in one go (and its lines and tags in theirs): a backup of years is a few round trips.
            entries = self.tr.write(
                [
                    NewEntry(
                        TransactionCreate(
                            date=t.date,
                            payee=t.payee,
                            comment=t.comment,
                            postings=[
                                PostingCreate(
                                    account_id=ids[p.account],
                                    side=p.side,
                                    amount=p.amount,
                                    # a person's account is in the budget: an older file's settlement may still carry
                                    # the bill's category there, which the bill itself now counts on its own day
                                    category_id=cats.get(p.category)
                                    if p.category and people_roles.get(p.account) not in ("receivable", "payable")
                                    else None,
                                    posted_on=p.posted_on,
                                )
                                for p in t.postings
                            ],
                            tags=t.tags,
                            source=t.source,
                            external_id=t.external_id,
                            source_url=t.source_url,
                        ),
                        created_via=t.created_via,
                        updated_via=t.updated_via,
                        recurring=(rules[t.recurring_id], t.recurring_date)
                        if t.recurring_id and t.recurring_date
                        else None,
                    )
                    for t in file.transactions
                ]
            )
            by_old_id = {t.id: entry for t, entry in zip(file.transactions, entries, strict=True)}
            made = {old_id: entry.id for old_id, entry in by_old_id.items()}
            for t in file.transactions:  # links last: every entry has its new id by now
                if t.related_id in made:
                    by_old_id[t.id].related_id = made[t.related_id]
                    db.add(by_old_id[t.id])
            # An older file's monthly plan becomes fills on the 1st of each month, as migration a8c0e2f4b6d9 turned the
            # books' own plan into fills (a negative row is a take-back; a later row for the same month and category
            # wins, as when they were assigned one after the other).
            envs: dict[UUID, UUID] = {}
            for e in file.envelopes:
                envs[e.id] = self.er.add_envelope(
                    Envelope(
                        user_id=self.er.uid,
                        name=e.name,
                        details=e.details,
                        icon=e.icon if e.icon in CHOOSABLE_ICONS else DEFAULT_ICON,
                        tint=e.tint if e.tint in TINTS else None,
                        closed_on=e.closed_on,
                    )
                ).id
            plan = {
                (row.month, envs[row.category_id]): row.amount
                for row in self._spending_plan(file)
                if row.category_id in envs
            }
            self.er.add_many(
                [
                    EnvelopeMove(
                        user_id=self.er.uid,
                        date=month,
                        from_envelope_id=None if amount > 0 else envelope_id,
                        to_envelope_id=envelope_id if amount > 0 else None,
                        amount=abs(amount),
                        note=PLAN_NOTE,
                    )
                    for (month, envelope_id), amount in plan.items()
                    if amount != 0
                ]
                + [
                    EnvelopeMove(
                        user_id=self.er.uid,
                        date=move.date,
                        from_envelope_id=envs[move.from_envelope_id] if move.from_envelope_id else None,
                        to_envelope_id=envs[move.to_envelope_id] if move.to_envelope_id else None,
                        amount=move.amount,
                        note=move.note,
                    )
                    for move in file.envelope_moves
                ]
            )
            self.er.add_spends(
                [
                    EnvelopeSpend(
                        user_id=self.er.uid,
                        transaction_id=by_old_id[t.id].id,
                        envelope_id=envs[part.envelope],
                        amount=part.amount,
                    )
                    for t in file.transactions
                    for part in t.envelopes
                ]
            )
            self._apply_party(file, contact_ids, made, ids, cats)
            # A file made before the four types: its investments and loans, own groups and accounts outside the budget
            # become today's books by the same conversion a person's books went through (deciding what it cannot ask).
            db.flush()
            # An account the file kept outside the budget (a home loan, a fund, a property) tracked a worth: it is retired
            # like an investment or a loan, never put in the budget as Cash or Credit.
            people = {
                a
                for c in file.contacts
                for a in (
                    c.receivable_account,
                    c.payable_account,
                    c.receivable_outside_account,
                    c.payable_outside_account,
                )
                if a is not None
            }
            parents = {a.parent_id for a in file.accounts if a.parent_id is not None}
            groups = {
                ids[a.id]
                for a in file.accounts
                if a.id in ids and (a.new_accounts_in_budget is not None or a.id in parents or a.system_key)
            }
            outside = {
                ids[a.id]
                for a in file.accounts
                if a.parent_id is not None
                and a.id in ids
                and a.on_budget is False  # said so by a file from before the four types; newer files say nothing
                and a.id not in people
                and ids[a.id] not in groups
                and a.name != OPENING_BALANCES_ACCOUNT_NAME
            }
            # The old files' built-in groups (the four types, Investments, Loans), by key: their accounts move straight
            # under the roots with that type, or are retired.
            keys = {ids[a.id]: a.system_key for a in file.accounts if a.system_key and a.id in ids}
            conversion = CashFlowConversion(self.accounts, self.tr, self.rr, CategoryService(self.accounts))
            conversion.apply(conversion.plan(keys, retire_ids=outside, group_ids=groups), commit=False)
            if file.version < 9:  # an older file's split, from its category lines as the envelopes read them then
                db.flush()
                self._split_from_categories({cats[k]: v for k, v in envs.items() if k in cats})
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            self.accounts.reset_defaults()
