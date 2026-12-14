"""Export to and import from the ledger journal format (and CSV for spreadsheets)."""

import csv
import io
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date as Date
from decimal import Decimal
from typing import cast
from uuid import UUID, uuid4

from pydantic import ValidationError

from ..category_icons import CHOOSABLE as CHOOSABLE_ICONS
from ..category_icons import DEFAULT as DEFAULT_ICON
from ..category_icons import SYSTEM as SYSTEM_ICONS
from ..clock import local_today
from ..config import settings
from ..ledger import AccountDecl, LedgerPosting, LedgerTransaction, parse, write
from ..ledger.model import Journal
from ..ledger.parse import _plain
from ..limits import LimitReached, ensure_room
from ..models import Account
from ..models.category import BudgetCategory
from ..models.transaction import Posting, PostingSide
from ..models.utils import normalize_amount
from ..repositories import AccountRepository, CategoryRepository, ProfileRepository, TransactionRepository
from ..schemas.account import AccountBase, AccountType
from ..schemas.category import CategoryCreate
from ..schemas.data import ImportSummary
from ..schemas.transaction import PostingCreate, TransactionCreate
from ..tags import clean_names
from .account import GROUP_POSTING_ROOT_NAMES, OPENING_BALANCES_ACCOUNT_NAME, AccountService
from .account_types import CONTACTS_NAME, MONEY_KEYS, TYPE_NAMES, TYPE_ROOTS, current_key
from .flatten import flat_category_names

MAX_REPORTED_ERRORS = 20
ROOT_ALIASES = {
    "assets": "Assets",
    "asset": "Assets",
    "liabilities": "Liabilities",
    "liability": "Liabilities",
    "equity": "Equity",
    "income": "Income",
    "revenue": "Income",
    "revenues": "Income",
    "expenses": "Expenses",
    "expense": "Expenses",
}
OPENING_BALANCE_NAMES = {"opening balances", "opening balance"}
# The account types by the names a file may give them: their own, and the older types folded into them
# (Bank Account and Prepaid Wallet are Cash now, Credit Card is Credit).
TYPE_ALIASES = {
    **{name.casefold(): name for name in TYPE_NAMES.values()},
    "credits": "Credit",
    "bank account": "Cash",
    "bank accounts": "Cash",
    "prepaid wallet": "Cash",
    "prepaid wallets": "Cash",
    "credit card": "Credit",
    "credit cards": "Credit",
    "investment": "Reserve",  # the type's name until 2026-12-05
    "investments": "Reserve",
    "reserves": "Reserve",
    "loans": "Loan",
}
TYPE_ROOT_OF = {name: TYPE_ROOTS[key] for key, name in TYPE_NAMES.items()}
TYPE_KEY_OF = {name: key for key, name in TYPE_NAMES.items()}
NOT_A_TYPE = "accounts go under Assets:Cash, Assets:Reserve, Liabilities:Credit or Liabilities:Loan"
# A journal path's place against the budget: the types' own names (Cash and Credit inside, Reserve and Loan outside).
INSIDE_NAMES = frozenset(TYPE_NAMES[k] for k in MONEY_KEYS)
OUTSIDE_NAMES = frozenset(TYPE_NAMES.values()) - INSIDE_NAMES
PLACEHOLDER = UUID(int=1)  # stands in for account ids while validating transactions
Key = tuple[str, ...]


class ImportRejected(ValueError):
    def __init__(self, summary: ImportSummary):
        super().__init__("; ".join(summary.errors))
        self.summary = summary


_TAGS_LINE = re.compile(r"^tags:\s*(.*)$", re.IGNORECASE)


def _take_tags(notes: list[str], line: int, errors: list[str]) -> tuple[list[str], list[str]]:
    """The notes without the `tags: a, b` line an export writes, and the tags that line named."""
    kept: list[str] = []
    tags: list[str] = []
    for note in notes:
        found = _TAGS_LINE.match(note.strip())
        if not found:
            kept.append(note)
            continue
        try:
            tags = clean_names([word for word in re.split(r"[,\s]+", found.group(1)) if word], older=True)
        except ValueError as e:
            errors.append(f"line {line}: {e}")
    return kept, tags


@dataclass
class _Planned:
    date: Date
    payee: str | None
    comment: str | None
    postings: list[tuple[Key, PostingSide, Decimal]]  # account, side, amount
    tags: list[str] = field(default_factory=list)
    # The category each line names (the key of its Expenses account), or None; parallel to `postings`.
    categories: list[Key | None] = field(default_factory=list)
    # The day each line posts when it is not the entry's date, or None; parallel to `postings`.
    posted: list[Date | None] = field(default_factory=list)


@dataclass
class _Plan:
    summary: ImportSummary = field(default_factory=ImportSummary)
    new_accounts: list[tuple[Key, str | None]] = field(default_factory=list)  # key, note
    # key (Expenses:Groceries), note, icon
    new_categories: list[tuple[Key, str | None, str]] = field(default_factory=list)
    # Each category path of the file (Expenses:Food:Groceries) as the flat category it becomes (Expenses:Groceries).
    category_flat: dict[Key, Key] = field(default_factory=dict)
    transactions: list[_Planned] = field(default_factory=list)


def _places(value: Decimal) -> int:
    exponent = value.normalize().as_tuple().exponent
    return max(0, -exponent) if isinstance(exponent, int) else 0


def _message(error: ValidationError) -> str:
    return "; ".join(item["msg"].removeprefix("Value error, ") for item in error.errors())


def _segment(name: str) -> str:
    """An account name as one ledger path segment."""
    return re.sub(r"\s+", " ", name.replace(":", "-")).strip()


def _resolve(path: str) -> Key:
    parts = [part.strip() for part in path.split(":")]
    if any(not part for part in parts):
        raise ValueError(f"'{path}' has an empty account name")
    root = ROOT_ALIASES.get(parts[0].casefold())
    if root is None:
        raise ValueError(f"'{path}' must start with Assets, Liabilities, Equity, Income or Expenses")
    parts[0] = root
    if root == "Equity" and len(parts) == 2 and parts[1].casefold() in OPENING_BALANCE_NAMES:
        parts[1] = OPENING_BALANCES_ACCOUNT_NAME
    if root in ("Assets", "Liabilities") and len(parts) >= 3 and parts[1].casefold() in TYPE_ALIASES:
        parts[1] = TYPE_ALIASES[parts[1].casefold()]
    return tuple(parts)


def _journal_key(account: Account, by_id: dict[UUID, Account]) -> Key:
    """An account as the journal names it: its path from the root (`Assets:Cash:HDFC`)."""
    names = [_segment(account.name)]
    current = account
    while current.parent_id is not None and current.parent_id in by_id:
        current = by_id[current.parent_id]
        names.append(_segment(current.name))
    return tuple(reversed(names))


def _kind_name(label: str) -> str | None:
    """The type a `; kind:` label names (its name, a plural of it, an older type's name or a key), or None."""
    return TYPE_ALIASES.get(label.strip().casefold()) or TYPE_NAMES.get(current_key(label.strip()) or "")


def _account_place_error(key: Key) -> str | None:
    """Why an account path cannot be an account any more (None when it can): under Assets and Liabilities an account is
    under its type ("Assets:Cash:HDFC"); under Equity there is only Opening Balances."""
    if key[0] == "Equity":
        return None if key[1:] == (OPENING_BALANCES_ACCOUNT_NAME,) or len(key) == 1 else NOT_A_TYPE
    if key[0] not in ("Assets", "Liabilities") or len(key) == 1:
        return None
    if key[1] == CONTACTS_NAME:
        return "a person's accounts come back only with the person, by restoring a backup"
    if TYPE_ROOT_OF.get(key[1]) != key[0] or len(key) > 3:
        return NOT_A_TYPE
    return None


CATEGORY_ROOTS = {"Expenses": "spending", "Income": "earning"}


def _is_category(key: Key) -> bool:
    """A path below Expenses or Income names a category here, not an account."""
    return len(key) >= 2 and key[0] in CATEGORY_ROOTS


def used_categories(journal: Journal, known: set[Key]) -> set[Key]:
    """The category paths a journal's lines post to or label (`; category: Food:Groceries`)."""
    found: set[Key] = set()
    for transaction in journal.transactions:
        for posting in transaction.postings:
            labels = [f"{root}:{posting.category}" for root in CATEGORY_ROOTS] if posting.category else []
            for path in (posting.account, *labels):
                try:
                    key = _resolve(path)
                except ValueError:
                    continue
                if key in known:
                    found.add(key)
    return found


def _formula_safe(text: str | None) -> str:
    text = text or ""
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


class DataService:
    def __init__(
        self, accounts: AccountService, ar: AccountRepository, tr: TransactionRepository, pr: ProfileRepository
    ):
        self.accounts = accounts
        self.ar = ar
        self.tr = tr
        self.pr = pr

    # --- export -----------------------------------------------------------

    def _snapshot(self):
        accounts = self.accounts.ensure_roots()
        by_id = {a.id: a for a in accounts}

        paths = {account_id: ":".join(_journal_key(by_id[account_id], by_id)) for account_id in by_id}
        postings: dict[UUID, list] = {}
        for posting in sorted(self.tr.all_postings(), key=lambda p: (p.side != PostingSide.DEBIT, p.created)):
            postings.setdefault(posting.transaction_id, []).append(posting)
        transactions = sorted(self.tr.list(), key=lambda t: (t.date, t.created))
        return accounts, paths, postings, transactions, self.tr.all_tag_map()

    def _category_paths(self) -> dict[UUID, str]:
        """Each category's name, as a ledger line names it below Expenses or Income ("Groceries")."""
        by_id = {c.id: c for c in CategoryRepository(self.ar.db, self.ar.uid).list()}
        return {category_id: category.name for category_id, category in by_id.items()}

    def _line_paths(
        self, accounts: Sequence[Account], paths: dict[UUID, str]
    ) -> tuple[Callable[[Posting], str], set[UUID]]:
        """How a line is named in a journal: a line on Expenses or Income is written as the account of its category
        (`Expenses:Groceries`, which is what other ledger tools expect); any other line by its account."""
        roots = {a.id for a in accounts if a.parent_id is None and a.name in CATEGORY_ROOTS}
        names = self._category_paths()

        def path_of(p: Posting) -> str:
            category = p.category_id
            if p.account_id in roots and category is not None and category in names:
                return f"{paths[p.account_id]}:{':'.join(_segment(n) for n in names[category].split(':'))}"
            return paths[p.account_id]

        return path_of, roots

    def export_ledger(self) -> str:
        accounts, paths, postings, transactions, tags = self._snapshot()
        path_of, roots = self._line_paths(accounts, paths)
        categories = CategoryRepository(self.ar.db, self.ar.uid).list()
        names = self._category_paths()
        decls = [
            AccountDecl(paths[a.id], a.details, kind=TYPE_NAMES.get(a.type or ""))
            for a in sorted(accounts, key=lambda a: paths[a.id])
            if a.parent_id is not None and a.system_key is None  # a type's parent is finode's own: not written
        ] + [
            AccountDecl(
                ("Expenses" if c.kind == "spending" else "Income")
                + ":"
                + ":".join(_segment(n) for n in names[c.id].split(":")),
                c.details,
                # The built-in Uncategorised's mark is not an icon a file can give a category: it is left out.
                icon=None if c.system_key else c.icon,
            )
            for c in sorted(categories, key=lambda c: (c.kind, names[c.id]))
        ]
        entries = []
        for t in transactions:
            lines = [
                LedgerPosting(
                    path_of(p),
                    p.amount if p.side == PostingSide.DEBIT else -p.amount,
                    # Only a label the account does not say itself (a payment into a loan: EMI) is written.
                    category=names.get(p.category_id) if p.account_id not in roots and p.category_id else None,
                    posted=p.posted_on if p.posted_on and p.posted_on != t.date else None,
                )
                for p in postings.get(t.id, [])
            ]
            if len(lines) >= 2:
                notes = [t.comment] if t.comment else []
                if tags.get(t.id):
                    notes.append(f"tags: {', '.join(tags[t.id])}")  # read back by an import
                entries.append(LedgerTransaction(t.date, t.payee or "", notes, lines))
        return write(decls, entries, local_today())

    def export_csv(self) -> str:
        accounts, paths, postings, transactions, tags = self._snapshot()
        path_of, _roots = self._line_paths(accounts, paths)
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["date", "payee", "note", "tags", "account", "category", "debit", "credit"])
        names = self._category_paths()
        for t in transactions:
            for p in postings.get(t.id, []):
                shown = format(normalize_amount(p.amount), "f")  # every decimal the currency has
                debit = shown if p.side == PostingSide.DEBIT else ""
                credit = shown if p.side == PostingSide.CREDIT else ""
                writer.writerow(
                    [
                        t.date.isoformat(),
                        _formula_safe(t.payee),
                        _formula_safe(t.comment),
                        ", ".join(tags.get(t.id, [])),
                        path_of(p),
                        names.get(p.category_id, "") if p.category_id else "",
                        debit,
                        credit,
                    ]
                )
        return out.getvalue()

    # --- import -----------------------------------------------------------

    def _category_keys(self) -> dict[Key, UUID]:
        """The categories as the journal paths that name them (`Expenses:Groceries`)."""
        found: dict[Key, UUID] = {}
        for category_id, path in self._category_paths().items():
            category = next(c for c in CategoryRepository(self.ar.db, self.ar.uid).list() if c.id == category_id)
            found[(("Expenses" if category.kind == "spending" else "Income"), *path.split(":"))] = category_id
        return found

    def can_import(self) -> bool:
        return not self.tr.list(limit=1)

    def _existing_keys(self) -> dict[Key, UUID]:
        accounts = self.accounts.ensure_roots()
        by_id = {a.id: a for a in accounts}
        return {_journal_key(a, by_id): a.id for a in accounts}

    def _plan(self, text: str) -> _Plan:
        plan = _Plan()
        errors = plan.summary.errors
        if not self.can_import():
            errors.append(
                "Import only works while you have no transactions. Export your data first if you want to start over."
            )
            return plan

        journal = parse(text)
        errors.extend(journal.errors)
        existing = self._existing_keys()
        currency = self.accounts.currency()
        by_aid = {a.id: a for a in self.accounts.ensure_roots()}

        def label_ok(label: str | None) -> bool:
            """Amounts may be written bare, or with the code or sign of the person's own currency."""
            return label is None or label.casefold() in {currency.code.casefold(), (currency.symbol or "").casefold()}

        # An account under Assets or Liabilities sits under its type (Assets:Cash:HDFC): the type an
        # account here already has, or the one its `; kind:` label names. finode never picks one.
        labels: dict[Key, str] = {}
        for decl in journal.accounts:
            if decl.kind is None:
                continue
            try:
                labelled = _resolve(decl.name)
            except ValueError:
                continue  # reported below
            kind = _kind_name(decl.kind)
            if kind is None:
                errors.append(
                    f"line {decl.line}: '{decl.kind}' is not a kind of account: use Cash, Credit, Reserve or Loan"
                )
            elif TYPE_ROOT_OF[kind] != labelled[0]:
                errors.append(f"line {decl.line}: '{':'.join(labelled)}' cannot be a {kind}")
            else:
                labels[labelled] = kind
        flat_existing = {(k[0], k[2]): k for k in existing if len(k) == 3 and k[1] in TYPE_ROOT_OF}
        untyped: set[Key] = set()
        kinds_posted: set[Key] = set()

        def canon(key: Key, line: int, posted: bool = True) -> Key:
            """`posted`: the key is a line's (a type's own segment is never posted to; an older export declares it)."""
            if key[0] not in ("Assets", "Liabilities") or len(key) != 2:
                return key
            if key in flat_existing:  # an account here already (one named like its type, "Cash", included)
                return flat_existing[key]
            if key in labels:
                return (key[0], labels[key], key[1])
            if key[1] in TYPE_ROOT_OF or key[1].casefold() in TYPE_ALIASES:  # Cash, or an older type's name
                if posted and key not in kinds_posted:
                    kinds_posted.add(key)
                    errors.append(
                        f"line {line}: '{':'.join(key)}' is a kind, not an account: post to one of its accounts"
                    )
                return key
            if key in existing:  # an account here already that is of no type
                return key
            if key not in untyped:
                untyped.add(key)
                errors.append(
                    f"line {line}: '{':'.join(key)}' has no type: add `; kind: Cash` (or Credit) to its `account` line"
                )
            return key

        # Accounts: everything declared or posted to, plus their parents.
        declared: dict[Key, tuple[str | None, int]] = {}
        used: dict[Key, int] = {}
        category_icons: dict[Key, tuple[str, int]] = {}  # a category's `; icon:` label, and its line
        for decl in journal.accounts:
            try:
                key = canon(_resolve(decl.name), decl.line, posted=False)
            except ValueError as e:
                errors.append(f"line {decl.line}: {e}")
                continue
            declared.setdefault(key, (decl.note, decl.line))
            if decl.icon:
                category_icons.setdefault(key, (decl.icon, decl.line))
        for transaction in journal.transactions:
            for posting in transaction.postings:
                if posting.amount == 0:
                    continue
                try:
                    key = canon(_resolve(posting.account), posting.line)
                except ValueError as e:
                    errors.append(f"line {posting.line}: {e}")
                    continue
                used.setdefault(key, posting.line)
                if not label_ok(posting.commodity):
                    errors.append(
                        f"line {posting.line}: the amount is in '{posting.commodity}' but your currency is "
                        f"{currency.code}: finode keeps one currency (you can change it in Settings before importing)"
                    )

        # Paths below Expenses and Income are categories here, not accounts: they are made as categories, and a line to
        # one posts to the Expenses or Income account with that category on it.
        category_notes: dict[Key, tuple[str | None, int]] = {}
        seen_paths: list[tuple[Key, tuple[str | None, int]]] = [
            *declared.items(),
            *((k, (None, n)) for k, n in used.items()),
        ]
        for key, meta in seen_paths:
            if _is_category(key):
                category_notes.setdefault(key, meta)
                if len(key) > 3:
                    errors.append(
                        f"line {meta[1]}: '{':'.join(key)}' is {len(key) - 1} levels deep: categories are one flat list "
                        "(an older file may have a category and a subcategory, no more)."
                    )
        declared = {k: v for k, v in declared.items() if not _is_category(k)}
        used = {k: v for k, v in used.items() if not _is_category(k)}
        existing_categories = self._category_keys()
        known_categories: set[Key] = set(existing_categories) | set(category_notes)
        for key in list(known_categories):
            if len(key) == 3:
                known_categories.add(key[:2])  # the group a category is in
        # An older file's subcategories become categories of their own (services/flatten.py): a group with no line of
        # its own goes, a clashing name takes its group's name.
        own_lines = used_categories(journal, known_categories)
        refs = {k: uuid4() for k in known_categories}
        flat_names, dropped = flat_category_names(
            [(refs[k], k[-1], CATEGORY_ROOTS[k[0]], refs[k[:2]] if len(k) == 3 else None) for k in known_categories],
            {refs[k] for k in own_lines},
        )
        plan.category_flat = {k: (k[0], flat_names[refs[k]]) for k in known_categories if refs[k] not in dropped}

        for key, (_, line) in declared.items():
            if (why := _account_place_error(key)) is not None:
                errors.append(f"line {line}: '{':'.join(key)}': {why}")
        for key, line in used.items():
            if (why := _account_place_error(key)) is not None and key not in declared:
                errors.append(f"line {line}: '{':'.join(key)}': {why}")

        known: set[Key] = set(existing) | set(declared) | set(used)
        for key in list(known):
            for depth in range(2, len(key)):
                known.add(key[:depth])
        parents = {key[:-1] for key in known if len(key) > 1}

        for key, line in used.items():
            label = ":".join(key)
            if len(key) == 1 and key[0] not in CATEGORY_ROOTS:
                errors.append(f"line {line}: cannot post to the top-level account '{label}'")
            elif key in parents and not (
                key[0] in GROUP_POSTING_ROOT_NAMES and key[1:] != (OPENING_BALANCES_ACCOUNT_NAME,)
            ):
                errors.append(
                    f"line {line}: '{label}' has sub-accounts, so it cannot be posted to; "
                    f"move those postings to a sub-account such as '{label}:Other'"
                )

        new = sorted((key for key in known if key not in existing), key=lambda k: (len(k), k))
        for key in new:
            if key in untyped or (len(key) == 2 and (key[1] in TYPE_ROOT_OF or key[1].casefold() in TYPE_ALIASES)):
                continue  # refused above; a type's own parent (Assets:Cash) is finode's
            note = declared.get(key, (None, 0))[0]
            try:
                AccountBase(name=key[-1], details=note, parent_id=PLACEHOLDER)
            except ValidationError as e:
                line = declared.get(key, (None, used.get(key, 0)))[1]
                errors.append(f"line {line}: account '{':'.join(key)}': {_message(e)}")
            plan.new_accounts.append((key, note))

        for key in sorted((k for k in plan.category_flat if k not in existing_categories), key=lambda k: (len(k), k)):
            note, line = category_notes.get(key, (None, 0))
            flat = plan.category_flat[key]
            icon, icon_line = category_icons.get(key, (DEFAULT_ICON, line))
            if icon in SYSTEM_ICONS:  # a mark no category chooses (an older export's Uncategorised): as if unlabelled
                icon = DEFAULT_ICON
            if icon not in CHOOSABLE_ICONS:
                errors.append(f"line {icon_line}: '{icon}' is not one of finode's category icons")
                icon = DEFAULT_ICON
            try:
                CategoryCreate(name=flat[-1], kind=CATEGORY_ROOTS[key[0]], details=note, icon=icon)  # type: ignore[arg-type]
            except ValidationError as e:
                errors.append(f"line {line}: category '{':'.join(key)}': {_message(e)}")
            plan.new_categories.append((flat, note, icon))

        totals = {"Assets": Decimal("0.00"), "Liabilities": Decimal("0.00")}
        for transaction in journal.transactions:
            lines = [p for p in transaction.postings if p.amount != 0]
            if not lines:
                plan.summary.skipped_empty += 1
                continue
            payee = transaction.payee or None
            notes = list(transaction.notes)
            if payee and len(payee) > 40:
                notes.insert(0, payee)
                payee = payee[:40].rstrip()
            notes, tags = _take_tags(notes, transaction.line, errors)
            comment = " · ".join(notes) or None
            planned = self._plan_transaction(
                transaction,
                lines,
                payee,
                comment,
                currency.decimals,
                errors,
                tags,
                known | set(existing) | known_categories,
                lambda key: canon(key, 0, posted=False),
            )
            if planned is None:
                continue
            for key, side, amount in planned.postings:
                if key[0] in totals:
                    sign = 1 if (side == PostingSide.DEBIT) == (key[0] == "Assets") else -1
                    totals[key[0]] += sign * amount
            plan.transactions.append(planned)

        summary = plan.summary
        summary.new_accounts = [":".join(key) for key, _ in plan.new_accounts]
        summary.new_categories = [":".join(key) for key, *_ in plan.new_categories]
        summary.accounts_reused = sum(1 for key in known if key in existing and len(key) > 1)
        summary.transactions = len(plan.transactions)
        if plan.transactions:
            summary.date_from = min(t.date for t in plan.transactions)
            summary.date_to = max(t.date for t in plan.transactions)
        summary.assets = totals["Assets"]
        summary.liabilities = totals["Liabilities"]
        if not plan.transactions and not errors:
            errors.append("The file has no transactions to import.")
        for room in (
            lambda: ensure_room(len(by_aid), settings.max_accounts, "accounts", len(plan.new_accounts)),
            lambda: ensure_room(
                len(existing_categories), settings.max_categories, "categories", len(plan.new_categories)
            ),
            lambda: ensure_room(self.tr.count(), settings.max_transactions, "transactions", len(plan.transactions)),
            lambda: ensure_room(
                self.tr.count_tags(),
                settings.max_tags,
                "tags",
                len({n for t in plan.transactions for n in t.tags}),
            ),
        ):
            try:
                room()
            except LimitReached as e:
                errors.append(f"This file is too big for your limits: {e}")
        if len(errors) > MAX_REPORTED_ERRORS:
            extra = len(errors) - MAX_REPORTED_ERRORS
            del errors[MAX_REPORTED_ERRORS:]
            errors.append(f"…and {extra} more problems")
        return plan

    def _plan_transaction(
        self,
        transaction: LedgerTransaction,
        lines: list[LedgerPosting],
        payee: str | None,
        comment: str | None,
        decimals: int,
        errors: list[str],
        tags: list[str] | None = None,
        known: set[Key] | None = None,
        canon: Callable[[Key], Key] | None = None,
    ) -> _Planned | None:
        """One transaction: its postings, checked the way entering it by hand would be."""
        try:
            keys = [(canon or (lambda k: k))(_resolve(p.account)) for p in lines]
        except ValueError:
            return None  # already reported while collecting accounts

        postings = []
        categories: list[Key | None] = []
        posted: list[Date | None] = []
        for posting, key in zip(lines, keys, strict=False):
            amount = abs(posting.amount)
            side = PostingSide.DEBIT if posting.amount > 0 else PostingSide.CREDIT
            if _places(amount) > decimals:
                errors.append(
                    f"line {posting.line}: '{_plain(amount)}' has more than {decimals} "
                    f"decimal place{'' if decimals == 1 else 's'}, which is what your currency allows"
                )
                return None
            if posting.posted is not None and posting.posted < transaction.date:
                errors.append(f"line {posting.line}: a line cannot post before the entry's own date")
                return None
            postings.append((key, side, amount))
            posted.append(posting.posted)
            before = len(errors)
            categories.append(self._line_category(posting, key, known or set(), errors))
            if len(errors) > before:
                return None
        if any(len(k) == 3 and k[1] in INSIDE_NAMES for k, _, _ in postings):
            for (key, side, _), label in zip(postings, categories, strict=True):
                if len(key) == 3 and key[1] in OUTSIDE_NAMES and label is None:
                    way = "into" if side == PostingSide.DEBIT else "out of"
                    errors.append(
                        f"line {transaction.line}: money {way} '{':'.join(key)}' crosses the budget's edge: "
                        "label that line with a category (; category: SIP)"
                    )
                    return None

        debits = sum((a for _, s, a in postings if s == PostingSide.DEBIT), Decimal(0))
        credits = sum((a for _, s, a in postings if s == PostingSide.CREDIT), Decimal(0))
        if debits != credits:
            errors.append(f"line {transaction.line}: does not balance (off by {_plain(abs(debits - credits))})")
            return None
        try:
            TransactionCreate(
                date=transaction.date,
                payee=payee,
                comment=comment,
                postings=[PostingCreate(account_id=PLACEHOLDER, side=s, amount=a) for _, s, a in postings],
                tags=tags or [],
            )
        except ValidationError as e:
            errors.append(f"line {transaction.line}: {_message(e)}")
            return None
        return _Planned(transaction.date, payee, comment, postings, tags or [], categories, posted)

    @staticmethod
    def _line_category(posting: LedgerPosting, key: Key, known: set[Key], errors: list[str]) -> Key | None:
        """The category a line names (`; category: EMI`) as its journal path (`Expenses:EMI`, or `Income:Redeemed` for
        an earning one), checked: it must be a category of the file or the books, a line to a category's own path can
        only name that category, none goes on an account inside the budget, and an earning one only on money coming
        out of a Reserve or a Loan."""
        if not posting.category:
            return None
        try:
            spending, earning = (_resolve(f"{root}:{posting.category}") for root in CATEGORY_ROOTS)
        except ValueError:
            errors.append(f"line {posting.line}: '{posting.category}' is not a category name")
            return None
        named = spending if spending in known or earning not in known else earning
        coming_out = len(key) == 3 and key[1] in OUTSIDE_NAMES and posting.amount < 0
        if named not in known:
            errors.append(f"line {posting.line}: the category '{posting.category}' is not a category here")
        elif key[0] in ("Expenses", "Income"):
            if key != named:
                errors.append(f"line {posting.line}: '{':'.join(key)}' is its own category; leave the label out")
        elif len(key) == 3 and key[1] in INSIDE_NAMES:
            errors.append(
                f"line {posting.line}: a category goes on the other side of the entry, "
                f"not on '{':'.join(key)}' (money in the budget)"
            )
        elif named == earning and not coming_out:
            if spending in known:
                return spending
            errors.append(
                f"line {posting.line}: '{posting.category}' is an earning category: it labels only money coming out "
                "of a Reserve or a Loan"
            )
        elif named == spending and coming_out and earning in known:
            return earning
        return named

    def preview_import(self, text: str) -> ImportSummary:
        return self._plan(text).summary

    def run_import(self, text: str) -> ImportSummary:
        plan = self._plan(text)
        if plan.summary.errors:
            raise ImportRejected(plan.summary)
        ids = self._existing_keys()
        try:
            for key, note in plan.new_accounts:
                kind = TYPE_KEY_OF.get(key[1]) if len(key) == 3 else None
                created = self.ar.create(
                    AccountBase(
                        name=key[-1], details=note, parent_id=ids[key[:-1]], type=cast(AccountType | None, kind)
                    )
                )
                ids[key] = created.id
            flat = plan.category_flat
            categories = self._category_keys()
            repository = CategoryRepository(self.ar.db, self.ar.uid)
            for key, note, icon in plan.new_categories:
                made = repository.add(
                    BudgetCategory(
                        user_id=self.ar.uid,
                        name=key[-1],
                        details=note,
                        kind=CATEGORY_ROOTS[key[0]],
                        icon=icon,
                    )
                )
                categories[key] = made.id

            def line(
                key: Key, side: PostingSide, amount: Decimal, label: Key | None, posted: Date | None
            ) -> PostingCreate:
                if _is_category(key):  # an expense or an income: the root account, labelled with the category
                    return PostingCreate(
                        account_id=ids[key[:1]],
                        side=side,
                        amount=amount,
                        category_id=categories[flat.get(key, key)],
                        posted_on=posted,
                    )
                return PostingCreate(
                    account_id=ids[key],
                    side=side,
                    amount=amount,
                    category_id=categories[flat.get(label, label)] if label else None,
                    posted_on=posted,
                )

            self.tr.create_many(  # together: a journal of years is a few round trips, not three for each entry
                [
                    TransactionCreate(
                        date=planned.date,
                        payee=planned.payee,
                        comment=planned.comment,
                        postings=[
                            line(k, s, a, c, d)
                            for (k, s, a), c, d in zip(
                                planned.postings, planned.categories, planned.posted, strict=True
                            )
                        ],
                        tags=planned.tags,
                    )
                    for planned in plan.transactions
                ],
                origin="import",
            )
            self.tr.db.commit()
        except Exception:
            self.tr.db.rollback()
            raise
        finally:
            self.accounts.reset_defaults()
        return plan.summary
