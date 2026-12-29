"""The rows of a list of transactions, as every list shows them (the finode app's view endpoints): what each
row is called, its second line, which way the money went, and the lists' summary and filter choices."""

from __future__ import annotations

import calendar
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date as Date
from datetime import timedelta
from decimal import Decimal
from typing import Literal, Protocol
from uuid import UUID

from ...category_icons import CONTACT, OPENING
from ...models.transaction import PostingSide
from ...schemas import AccountRead
from ...schemas.account import RegisterEntry
from ...schemas.category import CategoryRead
from ...schemas.shared_expense import SharedWithRead
from ...schemas.transaction import PostingBase, RelatedRef, TransactionRead
from ...tags import clean_tag
from ..contacts.contact import ContactService
from ..contacts.expense_sharing import ExpenseSharingService
from ..ledger.account_tree import build_tree, contact_labels, without_contacts
from ..ledger.account_types import in_budget, type_icon
from ..ledger.row_icon import IconLine, row_icon, row_tint
from ..ledger.transaction import TransactionService
from .month_bars import MonthBar, month_bars

PAGE_SIZE = 25

# How many entries dated ahead the transactions page lists under "upcoming".
UPCOMING_LIMIT = 100
KIND_FILTERS = {"expense": "expense", "income": "income", "transfer": "transfer"}
HOME_FIRST = 8  # Home starts with this many entries (a day is finished); "Show more" sizes are the app's
RowKind = Literal["expense", "income", "transfer"]
FilterKey = Literal["account", "category", "merchant", "tag"]
OPENING_BALANCES = "Opening Balances"
STOCK_OPENING_NOTE = "Initial account balance"


@dataclass(frozen=True)
class LinePart:
    """One piece of a row's second line: what joins it to the piece before (" · ", " to ", " · with "), its text
    ("HDFC Card (+1)") and, when it names an account or a contact, that account type's icon or the person mark."""

    text: str
    joint: str = ""
    icon: str | None = None


@dataclass
class UpcomingItem:
    """One entry dated ahead, as the "upcoming" card shows it."""

    transaction_id: UUID
    date: Date
    title: str
    line: list[LinePart]
    amount: Decimal
    income: bool = False
    icon: str = "arrow-left-right"
    # Spending, earning or a move between accounts: the figure's sign ("−", "+", none).
    kind: RowKind = "transfer"
    # The colour picked for the category it leads with; None: the icon's own.
    tint: str | None = None


@dataclass
class TransactionRow:
    transaction: TransactionRead
    amount: Decimal
    kind: RowKind
    # The icon the row leads with (services/ledger/row_icon.py).
    icon: str
    # The colour picked for the category it leads with; None: the icon's own (services/ledger/row_icon.row_tint).
    tint: str | None = None
    # What the row is called without a payee (where the money went) and its quiet second line (`row_line`).
    unnamed: str = ""
    line: list[LinePart] = field(default_factory=list)
    # The earlier entry this one is related to, with its date and amount, when a list loaded it (`list_rows`).
    related: RelatedRef | None = None
    is_system: bool = False

    @property
    def is_opening(self) -> bool:
        """One account's opening balance (several on one day fold into one row)."""
        return self.transaction.payee == "Opening balance"

    @property
    def title(self) -> str:
        """The payee; without one, where the money went."""
        return self.transaction.payee or self.unnamed


class Leg(Protocol):
    """A line of an entry, as a row's second line reads it."""

    @property
    def account_id(self) -> UUID: ...

    @property
    def category_id(self) -> UUID | None: ...

    @property
    def amount(self) -> Decimal: ...


@dataclass
class AccountIndex:
    names: dict[UUID, str]
    roots: dict[UUID, str]
    # The categories' names: a line on Expenses or Income is named for what it was for.
    categories: dict[UUID, str] = field(default_factory=dict)
    # What a row leads with: the categories' icons, the contacts' accounts and Opening Balances (services/ledger/row_icon.py).
    icons: dict[UUID, str] = field(default_factory=dict)
    # The colours people picked for their categories (only those given one).
    tints: dict[UUID, str] = field(default_factory=dict)
    contacts: frozenset[UUID] = frozenset()
    opening: UUID | None = None
    # Each typed account's type icon: a transfer shows the receiving account's.
    types: dict[UUID, str] = field(default_factory=dict)
    # Whose each of the contacts' accounts is.
    contact_names: dict[UUID, str] = field(default_factory=dict)
    # The accounts inside the budget.
    budget: frozenset[UUID] = frozenset()

    @classmethod
    def build(cls, accounts: list[AccountRead], categories: list[CategoryRead] | None = None) -> AccountIndex:
        contact_names, labels = contact_labels(accounts)
        names = {a.id: labels.get(a.id, a.name) for a in accounts}
        roots = {node.account.id: root.account.name for root in build_tree(accounts) for node in root.walk()}
        return cls(
            names,
            roots,
            {c.id: c.name for c in categories or []},
            {c.id: c.icon for c in categories or []},
            {c.id: c.tint for c in categories or [] if c.tint},
            frozenset(a.id for a in accounts if a.contact_account),
            next((a.id for a in accounts if a.name == OPENING_BALANCES and roots.get(a.id) == "Equity"), None),
            {a.id: icon for a in accounts if (icon := type_icon(a))},
            contact_names,
            frozenset(a.id for a in accounts if in_budget(a)),
        )

    def line_icon(self, account_id: UUID) -> str | None:
        """The mark beside an account in an entry's own page: a person, Opening Balances or the account's type."""
        if account_id in self.contacts:
            return CONTACT
        return OPENING if account_id == self.opening else self.types.get(account_id)

    def icon(self, lines: list[IconLine], into: list[UUID]) -> str:
        """The icon a row of these lines leads with; `into` is the accounts on the debit side."""
        return row_icon(lines, into, self.roots, self.icons, self.contacts, self.opening, self.types)

    def tint(self, lines: list[IconLine]) -> str | None:
        """The colour picked for the category a row of these lines leads with, if any (services/ledger/row_icon.row_tint)."""
        return row_tint(lines, self.roots, self.tints)

    def line_name(self, posting: PostingBase) -> str:
        """What a line is called in an entry's sheet: its category when it sits on Expenses or Income, else its
        account."""
        if self.is_category(posting):
            return self.category_name(posting.account_id, posting.category_id)
        return self.names.get(posting.account_id, "?")

    def category_name(self, account_id: UUID, category_id: UUID | None) -> str:
        """A line on Expenses or Income by its category; one with none (money that stays outside the budget, such as
        interest added to a loan) by the root itself: Expenses, Income."""
        if category_id is None:
            return self.roots.get(account_id) or "Uncategorised"
        return self.categories.get(category_id, "Uncategorised")

    def is_category(self, leg: Leg | PostingBase) -> bool:
        return self.roots.get(leg.account_id) in ("Expenses", "Income")

    def label(self, leg: Leg) -> tuple[str, str | None]:
        """What a line is called in a list and the icon beside it: a category by its name (its icon is the row's
        tile), a person by their name with the person mark, an account by its name with its type's icon."""
        if self.is_category(leg):
            return self.category_name(leg.account_id, leg.category_id), None
        if leg.account_id in self.contact_names:
            return self.contact_names[leg.account_id], CONTACT
        return self.names.get(leg.account_id, "?"), self.types.get(leg.account_id)


def _piece(index: AccountIndex, legs: Iterable[Leg], joint: str = "") -> LinePart | None:
    """Several lines as one piece of the line: the name with the most money (a tie goes to the name first in the
    alphabet), then "(+N)" for the others; lines with one name add up first."""
    totals: dict[str, Decimal] = {}
    icons: dict[str, str | None] = {}
    for leg in legs:
        name, icon = index.label(leg)
        totals[name] = totals.get(name, Decimal(0)) + leg.amount
        icons.setdefault(name, icon)
    if not totals:
        return None
    top = min(totals, key=lambda name: (-totals[name], name.casefold()))
    others = len(totals) - 1
    return LinePart(f"{top} (+{others})" if others else top, joint, icons[top])


def row_line(
    index: AccountIndex, debits: list[Leg], credits: list[Leg], payee: bool, note: str | None = None
) -> tuple[str, list[LinePart]]:
    """What a row is called without a payee, and its quiet second line, which says only what the row does not already
    show (the owner's choice, 2026-12-13, day cards; reference/ui-pages.md, "A row's second line"). The icon shows the
    category and the entry's own screen the account, so neither is repeated: the line names the categories only when
    there are several ("Household (+1)"), someone who paid for you, who a bill was shared with, then the note. Money
    between accounts or contacts reads "from to"; an opening balance or adjustment names just the account. Without a
    payee the title is where the money went: the category of a spending, the account of an income or a transfer."""
    if index.opening is not None and any(leg.account_id == index.opening for leg in [*debits, *credits]):
        found = _piece(index, (leg for leg in [*debits, *credits] if leg.account_id != index.opening))
        parts = [found] if found else []
        title = parts[0].text if parts else ""
    else:
        spent = [leg for leg in debits if index.is_category(leg)]
        earned = [leg for leg in credits if index.is_category(leg)]
        if spent or earned:
            spending = sum((leg.amount for leg in spent), Decimal(0)) >= sum((leg.amount for leg in earned), Decimal(0))
            side, other = (debits, credits) if spending else (credits, debits)
            account = _piece(index, (leg for leg in other if not index.is_category(leg)))
            categories = [leg for leg in side if index.is_category(leg)]
            category = _piece(index, categories)
            several = category if len({index.label(leg)[0] for leg in categories}) > 1 else None
            paid_by = _piece(index, (leg for leg in other if leg.account_id in index.contact_names), " · paid by ")
            shared = _piece(index, (leg for leg in side if leg.account_id in index.contact_names), " · with ")
            # Without a payee the title is where the money went: the category of a spending, the account of an income.
            into = category if spending else account
            if payee:
                pieces = [several, paid_by, shared]
            else:
                pieces = [paid_by, shared] if spending else [several]
        else:
            source = _piece(index, credits)
            into = _piece(index, debits, " to ")
            pieces = [source, into] if payee else [source]
        parts = [p for p in pieces if p is not None]
        title = into.text if into else ""
    if note:
        parts.append(LinePart(note, " · "))
    if parts and parts[0].joint:
        # The first piece drops the " · " before it but keeps its words: "With Anu", "Paid by Anu".
        words = parts[0].joint.removeprefix(" · ").removeprefix(" ")
        parts[0] = LinePart(parts[0].text, words[:1].upper() + words[1:], parts[0].icon)
    return title, parts


def to_row(transaction: TransactionRead, index: AccountIndex) -> TransactionRow:
    def touches(root: str, side: PostingSide) -> bool:
        return any(p.side == side and index.roots.get(p.account_id) == root for p in transaction.postings)

    kind: RowKind
    if touches("Expenses", PostingSide.DEBIT):
        kind = "expense"
    elif touches("Income", PostingSide.CREDIT):
        kind = "income"
    else:
        kind = "transfer"

    amount = sum(
        (p.amount for p in transaction.postings if p.side == PostingSide.DEBIT),
        Decimal("0.00"),
    )
    system = index.opening is not None and any(p.account_id == index.opening for p in transaction.postings)
    # An opening balance or adjustment says nothing with the stock note.
    note = None if system and transaction.comment == STOCK_OPENING_NOTE else transaction.comment
    unnamed, line = row_line(
        index,
        [p for p in transaction.postings if p.side == PostingSide.DEBIT],
        [p for p in transaction.postings if p.side == PostingSide.CREDIT],
        payee=bool(transaction.payee),
        note=note,
    )
    return TransactionRow(
        transaction=transaction,
        amount=amount,
        kind=kind,
        unnamed=unnamed,
        line=line,
        is_system=system,
        icon=index.icon(
            list(transaction.postings), [p.account_id for p in transaction.postings if p.side == PostingSide.DEBIT]
        ),
        tint=index.tint(list(transaction.postings)),
    )


def list_rows(
    chunk: list[TransactionRead], index: AccountIndex, transactions: TransactionService
) -> list[TransactionRow]:
    """The rows of a list, each with what it is related to (two more queries when anything is, none otherwise)."""
    refs = transactions.related_refs(t.related_id for t in chunk)
    rows = [to_row(t, index) for t in chunk]
    for row in rows:
        row.related = refs.get(row.transaction.related_id) if row.transaction.related_id else None
    return rows


def day_totals(rows: list[TransactionRow]) -> dict[Date, Decimal]:
    """What was spent each day (expenses only), for the days with more than one entry: a single entry's total would just
    repeat its row. A day is never split between pages, so a page's rows hold whole days."""
    by_day: dict[Date, list[TransactionRow]] = {}
    for row in rows:
        by_day.setdefault(row.transaction.date, []).append(row)
    totals = {}
    for day, items in by_day.items():
        spent = sum((r.amount for r in items if r.kind == "expense"), Decimal(0))
        if spent and len(items) > 1:
            totals[day] = spent
    return totals


@dataclass
class Summary:
    """How many entries match and, when they all go one way, what they come to ("spent" or "earned")."""

    count: int
    total: Decimal | None
    word: str


def summary_of(found: list[TransactionRead], index: AccountIndex) -> Summary:
    """How many entries match and, when they all go one way, what they come to."""
    rows = [to_row(t, index) for t in found]
    kinds = {r.kind for r in rows}
    word = {"expense": "spent", "income": "earned"}.get(next(iter(kinds)), "") if len(kinds) == 1 else ""
    return Summary(len(rows), sum((r.amount for r in rows), Decimal(0)) if word else None, word)


def upcoming_items(ahead: Iterable[TransactionRead], index: AccountIndex) -> list[UpcomingItem]:
    """Entries dated ahead as the "upcoming" card lists them, soonest first."""
    items = []
    for t in sorted(ahead, key=lambda t: (t.date, t.created)):
        r = to_row(t, index)
        items.append(UpcomingItem(t.id, t.date, r.title, r.line, r.amount, r.kind == "income", r.icon, r.kind, r.tint))
    return items


def filter_options(
    all_accounts: list[AccountRead], categories: list[CategoryRead], transactions: TransactionService
) -> dict:
    """The choices behind the Filter sheet: accounts (assets, liabilities, equity), categories, payees."""
    accounts: list[dict] = []
    for root in without_contacts(build_tree(all_accounts)):
        if root.account.name in ("Expenses", "Income"):
            continue
        parents: dict[int, str] = {}
        for node in root.walk():
            parents[node.depth] = node.account.name
            if node.depth == 0:
                continue
            sub = parents.get(node.depth - 1) if node.depth > 1 else ""
            accounts.append({"id": str(node.account.id), "name": node.account.name, "sub": sub})
    found = [{"id": str(c.id), "name": c.name, "sub": ""} for c in categories]
    return {"accounts": accounts, "categories": found, "merchants": [name for name, _ in transactions.payees()]}


def related_info(
    transactions: TransactionService, index: AccountIndex, transaction_id: UUID | None
) -> TransactionRow | None:
    """The entry a form or sheet says another is related to, as a row (payee, date, amount); None when there is none."""
    if transaction_id is None:
        return None
    found = transactions.read(transaction_id)
    return to_row(found, index) if found is not None else None


def origin_label(origin: str | None) -> str | None:
    """Who entered or changed a transaction, for people: "Claude (AI assistant)", "an import"."""
    if not origin:
        return None
    if origin.startswith("mcp:"):
        return f"{origin[4:]} (AI assistant)"
    return {"web": "the app", "api": "the API", "import": "an import", "recurring": "a recurring transaction"}.get(
        origin, origin
    )


# ---- one month of the list (the Transactions page, a part at a time) --------------------------------------------------


@dataclass
class ListFilters:
    """What the list is narrowed to, as the page's address gives it (ids as text: a bad one is the person's typo)."""

    account: str = ""
    category: str = ""
    merchant: str = ""
    tag: str = ""
    q: str = ""
    kind: str = ""

    @property
    def narrowing(self) -> bool:
        """A filter that the summary line adds up (search and kind do not)."""
        return bool(self.account or self.category or self.merchant.strip() or clean_tag(self.tag))

    @property
    def whole_list(self) -> bool:
        """Everything, or all of one tag: a list with a page of its own, whose quiet month says where to go next."""
        others = (self.account, self.category, self.merchant.strip(), self.q.strip(), KIND_FILTERS.get(self.kind))
        return not any(others)


@dataclass
class Applied:
    key: FilterKey
    label: str
    name: str


@dataclass
class MonthList:
    when: Date
    is_current: bool
    rows: list[TransactionRow]
    total: int
    summary: Summary | None
    upcoming: list[UpcomingItem]
    error: str | None
    applied: list[Applied]
    # For a month with nothing in it: the nearest day that has an entry, before it if there is one.
    nearest: Date | None = None
    # What was spent each month, of what the filters match (the first page only).
    months: list[MonthBar] = field(default_factory=list)

    @property
    def upcoming_total(self) -> Decimal | None:
        """What the schedule comes to; none when something coming in is mixed with what is going out."""
        if not self.upcoming or any(u.income for u in self.upcoming):
            return None
        return sum((u.amount for u in self.upcoming), Decimal(0))


def applied_filters(filters: ListFilters, index: AccountIndex) -> list[Applied]:
    """What is filtered, named as the person knows it."""
    out = []
    keys: tuple[tuple[FilterKey, str], ...] = (
        ("account", "Account"),
        ("category", "Category"),
        ("merchant", "Merchant"),
        ("tag", "Tag"),
    )
    for key, label in keys:
        value = getattr(filters, key).strip()
        if not value:
            continue
        if key == "tag":
            name = clean_tag(value)
        elif key == "merchant":
            name = value
        else:
            try:
                name = index.names.get(UUID(value)) or index.categories.get(UUID(value), "?")
            except ValueError:
                name = "?"
        out.append(Applied(key, label, name))
    return out


def month_list(
    transactions: TransactionService,
    index: AccountIndex,
    when: Date,
    today: Date,
    filters: ListFilters,
    offset: int = 0,
    limit: int = PAGE_SIZE,
) -> MonthList:
    """A page of one month's entries, newest first, up to today (a day is never split between pages); with a filter,
    the summary of everything it matches; on the first page of the current month, what is dated ahead."""
    is_current = when == today.replace(day=1)
    last = when.replace(day=calendar.monthrange(when.year, when.month)[1])
    kind = KIND_FILTERS.get(filters.kind)
    applied = applied_filters(filters, index)
    try:
        account = UUID(filters.account) if filters.account else None
        also = UUID(filters.category) if filters.category else None
    except ValueError as e:
        return MonthList(when, is_current, [], 0, None, [], f"Invalid filter: {e}", applied)
    who, tag, q = filters.merchant.strip() or None, clean_tag(filters.tag) or None, filters.q.strip()
    try:
        chunk, total = transactions.page(offset, limit, account, when, min(last, today), q, kind, also, who, tag)
        everything = (
            transactions.list(account, when, min(last, today), None, 0, q, kind, also, who, tag=tag)
            if filters.narrowing
            else None
        )
        # Everything dated ahead, however far (up to UPCOMING_LIMIT), soonest first: not only this month's.
        ahead = (
            transactions.list(account, today + timedelta(days=1), None, UPCOMING_LIMIT, 0, q, kind, also, who, tag=tag)
            if is_current and offset == 0
            else []
        )
    except ValueError as e:
        return MonthList(when, is_current, [], 0, None, [], f"Invalid filter: {e}", applied)
    return MonthList(
        when,
        is_current,
        list_rows(chunk, index, transactions),
        total,
        summary_of(everything, index) if everything is not None else None,
        upcoming_items(ahead, index),
        None,
        applied,
        transactions.nearest_day(when, last, today, tag) if total == 0 and filters.whole_list else None,
        month_bars(transactions.month_totals(today, account, q, kind, also, who, tag), today) if offset == 0 else [],
    )


# ---- one transaction's details (the sheet) ----------------------------------------------------------------------------


@dataclass
class Line:
    name: str
    amount: Decimal
    posted_on: Date | None
    # The account behind it, its mark, the person whose it is and whether it is in the budget; none for a category's line.
    account_id: UUID | None = None
    icon: str | None = None
    contact_id: UUID | None = None
    in_budget: bool = False


@dataclass
class Details:
    row: TransactionRow
    from_label: str
    to_label: str
    from_lines: list[Line]
    to_lines: list[Line]
    related_to: TransactionRow | None
    related: list[TransactionRow]
    contact_id: UUID | None
    contact_name: str | None
    loan_like: bool
    with_names: list[str]
    # Who a bill was shared with and what each still owes; none for anything else.
    shared_with: SharedWithRead | None
    added_by: str | None
    changed_by: str | None


SIDE_LABELS = {"expense": ("Paid from", "Spent on"), "income": ("Earned from", "Paid into"), "transfer": ("From", "To")}


def _assistant(origin: str | None) -> str | None:
    label = origin_label(origin)
    return label.replace(" (AI assistant)", "") if label else None


def transaction_details(
    transaction_id: UUID,
    transactions: TransactionService,
    contacts: ContactService,
    expenses: ExpenseSharingService,
    index: AccountIndex,
) -> Details | None:
    """What the details sheet shows about one entry; None when it is not the person's."""
    transaction = transactions.read(transaction_id)
    if transaction is None:
        return None
    # An entry made through a person (a loan, a shared bill, a settlement) is looked after on that contact's page.
    party = contacts.made_of(transaction_id)
    with_contact = contacts.read(party[0].contact_id) if party else None
    purposes = {r.purpose for r in party}
    # A loan, a borrowing or a bill shared with contacts is edited here too; the rest of what contacts made is on their page.
    # Not a bill a friend paid part of (recorded before 2026-12-22): the form cannot say that any more.
    bill = expenses.of_entry(transaction_id) if purposes == {"expense"} else None
    loan_like = bool(party) and (
        purposes <= {"loan", "borrowing"} or purposes == {"income"} or (bill is not None and not bill.paid_by_others)
    )
    names = {c.id: c.name for c in contacts.everyone()}
    row = to_row(transaction, index)
    owners = contacts.contact_by_account()

    def line(entry: TransactionRead, p: PostingBase) -> Line:
        said = Line(index.line_name(p), p.amount, p.posted_on if p.posted_on != entry.date else None)
        if index.is_category(p):
            return said
        said.account_id, said.icon = p.account_id, index.line_icon(p.account_id)
        said.contact_id, said.in_budget = owners.get(p.account_id), p.account_id in index.budget
        return said

    def lines(entry: TransactionRead, side: PostingSide) -> list[Line]:
        return [line(entry, p) for p in entry.postings if p.side == side]

    made, changed = transaction.created_via or "", transaction.updated_via or ""
    by_agent = made.startswith("mcp:") or changed.startswith("mcp:")
    from_label, to_label = SIDE_LABELS[row.kind]
    return Details(
        row=row,
        from_label=from_label,
        to_label=to_label,
        from_lines=lines(transaction, PostingSide.CREDIT),
        to_lines=lines(transaction, PostingSide.DEBIT),
        related_to=related_info(transactions, index, transaction.related_id),
        related=[to_row(r, index) for r in transactions.related(transaction_id)],
        contact_id=with_contact.id if with_contact else None,
        contact_name=with_contact.name if with_contact else None,
        loan_like=loan_like,
        with_names=sorted({names[r.contact_id] for r in party if r.contact_id in names}),
        shared_with=expenses.shared_with(bill) if bill is not None else None,
        added_by=_assistant(made) if by_agent and made else None,
        changed_by=_assistant(changed) if by_agent and changed and changed != made else None,
    )


@dataclass
class RegisterRow:
    """One entry on an account's or a category's own page: what it is called, the quiet line under it and the figure. `inflow` is money
    coming in (green, "+"); `outflow` money going out ("−"); `balance` the account's running balance (none on a category's
    page)."""

    id: UUID
    date: Date
    title: str
    sub: str
    related: RelatedRef | None
    amount: Decimal
    inflow: bool
    outflow: bool
    balance: Decimal | None
    # The icon the row leads with; none on a category's page (its header shows it once).
    icon: str | None = None
    # The colour picked for the category it leads with; None: the icon's own.
    tint: str | None = None


def is_inflow(root_name: str, change: Decimal) -> bool:
    """Money coming in, as an account's page marks it (green, "+"): what raises an asset account, and a payment into a
    liability (a card or loan), which lowers what is owed. A charge on a card is plain."""
    return (root_name == "Assets" and change > 0) or (root_name == "Liabilities" and change < 0)


def account_register_row(entry: RegisterEntry, root_name: str) -> RegisterRow:
    """An entry on an account's (or a group's) page. Its quiet line says only what the row does not show (2026-12-13,
    day cards): a group's entries name its accounts first, so rows of different accounts are told apart; a move to or
    from another account or a contact names it ("To ICICI Card"); then the note. A category is shown by the icon."""
    counter = ", ".join(entry.counter_accounts)
    inflow = is_inflow(root_name, entry.change)
    moved = entry.payee and counter and counter != OPENING_BALANCES and not entry.categorised
    route = [("From " if inflow else "To ") + counter] if moved else []
    parts = [*entry.accounts, *route, *([entry.comment] if entry.comment else [])]
    return RegisterRow(
        id=entry.transaction_id,
        date=entry.date,
        title=entry.payee or counter or ", ".join(entry.accounts),
        sub=" · ".join(parts),
        related=entry.related,
        amount=abs(entry.change),
        inflow=inflow,
        outflow=not inflow,
        balance=entry.balance,
        icon=entry.icon,
        tint=entry.tint,
    )


def category_register_row(entry: RegisterEntry, earning: bool) -> RegisterRow:
    """An entry on a category's page, signed as the money went: what was earned (or a refund of spending) came in, green
    with "+"; what was spent (or an earning given back) went out, with "−"."""
    counter = ", ".join(entry.counter_accounts)
    # The page names the category; the account is left to the entry's own screen (2026-12-13): only the note is new.
    sub = entry.comment or ""
    return RegisterRow(
        id=entry.transaction_id,
        date=entry.date,
        title=entry.payee or counter,
        sub=sub,
        related=entry.related,
        amount=abs(entry.change),
        inflow=(entry.change > 0) == earning,
        outflow=(entry.change > 0) != earning,
        balance=None,
    )
