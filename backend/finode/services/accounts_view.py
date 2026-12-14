"""What the Accounts page and an account's own page show: the account types as rows of cards, each card's quiet line,
and an account's balance, bill, coming-up entries and register. The finode app's views
(/api/views/accounts) read from here."""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from ..schemas.account import AccountMonth, CardBill, CardCycle, RegisterEntry
from . import cards
from .account import AccountService, RegisterPage
from .account_tree import Node, build_tree, without_contacts
from .account_types import MONEY_KEYS, TYPE_KEYS, TYPE_NAMES, TYPE_ROOTS, type_key
from .net_worth import NetWorth, net_worth
from .transaction_rows import LinePart, RegisterRow, UpcomingItem, account_register_row, is_inflow

# An account whose newest entry is older than this says so on its card; a newer one has nothing to add.
STALE_DAYS = 30


@dataclass
class Kind:
    """One row of cards on the Accounts page: one of the types (Cash, Credit, Reserve, Loan) and its accounts."""

    name: str
    root: str  # Assets or Liabilities: a liability reads "owed"
    items: list[Node]
    total: Decimal
    type: str

    @property
    def owed(self) -> bool:
        return self.root == "Liabilities"

    @property
    def all_closed(self) -> bool:
        """A kind whose accounts are all closed hides whole until closed ones are shown."""
        return bool(self.items) and all(n.closed for n in self.items)


@dataclass
class CardNote:
    """The one quiet line under a card's balance, when there is something to say: a card's bill ("Bill overdue",
    "Bill due 5 Dec", `soon` when within cards.DUE_SOON_DAYS), an account with no entries, or one untouched for a
    month ("No entry since 2 Oct")."""

    kind: Literal["overdue", "due", "empty", "stale"]
    on: date | None = None
    soon: bool = False


def find(roots: list[Node], account_id: UUID) -> Node | None:
    return next((n for root in roots for n in root.walk() if n.account.id == account_id), None)


def root_of(roots: list[Node], node: Node) -> Node:
    return next(r for r in roots if any(n is node for n in r.walk()))


def load(accounts: AccountService, account_id: UUID) -> tuple[list[Node], Node]:
    """The person's accounts as a tree, and the one asked for; LookupError when it is not theirs."""
    roots = build_tree(accounts.list())
    node = find(roots, account_id)
    if node is None:
        raise LookupError("account not found")
    return roots, node


def kinds(roots: list[Node], order: list[str] | None = None) -> list[Kind]:
    """The accounts as the page lists them: a row per type in the person's order (an empty one too), its total what
    its accounts hold (or, for Credit, owe)."""
    typed = [n for r in roots for n in r.walk() if n.account.type in TYPE_KEYS]
    rows = []
    for key in order or list(TYPE_KEYS):
        items = [n for n in typed if n.account.type == key]
        total = sum((n.account.balance for n in items), Decimal("0.00"))
        rows.append(Kind(TYPE_NAMES[key], TYPE_ROOTS[key], items, total, key))
    return rows


def mark_closed(roots: list[Node]) -> None:
    """Flag the closed accounts: the accounts page lists every open account, and keeps the closed ones behind "Load more"."""
    for root in roots:
        for node in root.walk():
            node.closed = node.account.closed_on is not None


def card_notes(
    nodes: list[Node], last: dict[UUID, date], bills: dict[UUID, CardBill], today: date
) -> dict[UUID, CardNote]:
    """Each open card's quiet line, when it has one."""
    stale_before = today - timedelta(days=STALE_DAYS)
    notes: dict[UUID, CardNote] = {}
    for node in nodes:
        account_id = node.account.id
        if node.account.closed_on is not None:
            continue
        bill, seen = bills.get(account_id), last.get(account_id)
        if bill and bill.bill > 0:
            overdue = bill.days_to_due < 0
            notes[account_id] = CardNote(
                "overdue" if overdue else "due",
                None if overdue else bill.due_date,
                bill.days_to_due <= cards.DUE_SOON_DAYS,
            )
        elif not seen:
            notes[account_id] = CardNote("empty")
        elif seen < stale_before:
            notes[account_id] = CardNote("stale", seen)
    return notes


@dataclass
class AccountsPage:
    kinds: list[Kind]
    # The accounts the person pinned, in the order of the rows below (the same cards again, no totals).
    pinned: list[Node]
    notes: dict[UUID, CardNote]
    # Whether any account is closed: "Load more" then shows them.
    has_closed: bool
    # The hero card: what the Cash accounts hold, and what is owed on the cards, apart (never one net figure). Only
    # the budget's types: Reserve and Loan are listed below it, not in it.
    in_accounts: Decimal
    owed_on_cards: Decimal
    # The two halves of the figure, under it as a key (2026-12-14): what the budget's accounts come to (Cash less
    # Credit) and what Reserve and Loan come to (put aside less still to repay). People's accounts are in neither.
    in_budget: Decimal
    outside_budget: Decimal
    # The page's figure: every account at what was paid, Reserve, Loan and people's included, and its sum.
    net_worth: NetWorth


def accounts_page(accounts: AccountService, today: date) -> AccountsPage:
    listed = accounts.list()
    roots = without_contacts(build_tree(listed))
    mark_closed(roots)
    shown = [r for r in roots if r.account.name in ("Assets", "Liabilities")]
    leaves = [n for r in shown for n in r.walk() if n.depth > 0 and not n.is_group]
    last, bills = accounts.glance(today)
    rows = kinds(shown, accounts.type_order())
    in_accounts = sum((k.total for k in rows if not k.owed and k.type in MONEY_KEYS), Decimal("0.00"))
    owed_on_cards = sum((k.total for k in rows if k.owed and k.type in MONEY_KEYS), Decimal("0.00"))
    outside = sum((-k.total if k.owed else k.total for k in rows if k.type not in MONEY_KEYS), Decimal("0.00"))
    return AccountsPage(
        kinds=rows,
        pinned=[n for k in rows for n in k.items if n.account.pinned and not n.closed],
        notes=card_notes([n for k in rows for n in k.items], last, bills, today),
        has_closed=any(n.closed for n in leaves),
        in_accounts=in_accounts,
        owed_on_cards=owed_on_cards,
        in_budget=in_accounts - owed_on_cards,
        outside_budget=outside,
        net_worth=net_worth(listed),
    )


def sub_line(node: Node, root: Node) -> str:
    """What an account's page says under its name: the type it is (Cash, Credit, Reserve, Loan); for a root or a type's parent, what it
    holds."""
    owed = root.account.name == "Liabilities"
    if node.account.type in TYPE_NAMES:
        return TYPE_NAMES[node.account.type]
    if not node.is_group:
        return "Other you owe" if owed else "Other"
    return "money I owe" if owed else "money I own"


@dataclass
class AccountPage:
    node: Node
    root: Node
    sub: str
    entries: list[RegisterRow]
    has_more: bool
    next_offset: int
    upcoming: list[UpcomingItem]
    upcoming_total: Decimal | None
    # With entries dated ahead, the balance they leave.
    balance_after: Decimal | None
    bill: CardBill | None
    # A card with its bill days: the billing cycle shown, whose entries are the ones listed.
    cycle: CardCycle | None
    # A Cash account: the month shown, whose entries are the ones listed.
    month: AccountMonth | None
    can_set_days: bool
    # The pin button in the header: an open account that holds entries; a group, a root or a closed account has none.
    can_pin: bool
    # Part of a group's balance that was posted to the group itself.
    direct: Decimal | None
    # A group's open accounts, as cards, and their quiet lines.
    cards: list[Node] = field(default_factory=list)
    notes: dict[UUID, CardNote] = field(default_factory=dict)

    @property
    def new_transaction_url(self) -> str | None:
        """The "+" in the bar starts an entry for this account and comes back here (a group, a closed account: none)."""
        account = self.node.account
        if not self.node.postable or account.closed_on:
            return None
        return f"/transactions/new?account={account.id}&back=/accounts/{account.id}"


# The accounts whose page shows a month at a time: money one holds (a card shows its billing cycles instead).
MONTH_TYPES = ("assets.cash",)


def _month_span(month: date | None, today: date) -> tuple[date, date]:
    """The month `month` falls in (never one still to come; this month by default): its first and last day."""
    this_month = today.replace(day=1)
    first = min((month or this_month).replace(day=1), this_month)
    return first, first.replace(day=calendar.monthrange(first.year, first.month)[1])


def account_page(
    accounts: AccountService,
    account_id: UUID,
    today: date,
    offset: int = 0,
    cycle: date | None = None,
    month: date | None = None,
) -> AccountPage:
    """An account's (or a group's) own page: its newest entries from `offset`, what is dated ahead, its bill. A card with
    its bill days shows one billing cycle (the one `cycle` falls in; the current one by default) and only its entries; a
    Cash account one month (the one `month` falls in; this one by default). LookupError for an account that is not the person's."""
    roots, node = load(accounts, account_id)
    root = root_of(roots, node)
    bill = None
    shown_cycle = None
    can_set_days = False
    if root.account.name == "Liabilities" and node.kind == "user" and node.postable:
        if not node.account.closed_on and node.account.statement_day is not None:
            both = accounts.bill_and_cycle(account_id, today, cycle)
            if both is not None:
                bill, shown_cycle = both
        can_set_days = node.account.statement_day is None and not node.account.closed_on
    span = (shown_cycle.start, shown_cycle.end) if shown_cycle else None
    by_month = node.kind == "user" and not node.is_group and type_key(node.account) in MONTH_TYPES
    if by_month:
        span = _month_span(month, today)
    page = accounts.register_page(account_id, today, offset, span=span, by_posting=not by_month) or RegisterPage(
        [], [], 0, 0, False, False
    )
    shown_month = None
    if by_month and span is not None:
        first, last = span
        current = last >= today
        following = last + timedelta(days=1)
        shown_month = AccountMonth(
            month=first.strftime("%Y-%m"),
            current=current,
            opening=page.opening,
            closing=page.opening + page.money_in - page.money_out,
            money_in=page.money_in,
            money_out=page.money_out,
            next=None if current else following.strftime("%Y-%m"),
        )

    def upcoming_sub(e: RegisterEntry) -> str:
        """What an entry dated ahead says under its name on the account's page: the other side and the note."""
        counter = ", ".join(e.counter_accounts) if e.payee else ""
        note = e.comment or ""
        return f"{counter} · {note}" if counter and note else counter or note

    # What is dated ahead is not history: it waits in its own card, soonest first, and out of the running list.
    upcoming = [
        UpcomingItem(
            e.transaction_id,
            e.date,
            e.payee or ", ".join(e.counter_accounts),
            [LinePart(sub)] if (sub := upcoming_sub(e)) else [],
            abs(e.change),
            is_inflow(root.account.name, e.change),
            e.icon,
            tint=e.tint,
        )
        for e in page.upcoming
    ]
    signs = {e.change > 0 for e in page.upcoming}
    shown_cards = [c for c in node.children if not c.account.closed_on] if node.is_group else []
    notes = card_notes(shown_cards, *accounts.glance(today), today) if shown_cards else {}
    return AccountPage(
        node=node,
        root=root,
        sub=sub_line(node, root),
        entries=[account_register_row(e, root.account.name) for e in page.entries],
        has_more=page.has_more,
        next_offset=page.next_offset,
        upcoming=upcoming,
        upcoming_total=sum((u.amount for u in upcoming), Decimal("0.00")) if upcoming and len(signs) == 1 else None,
        balance_after=page.upcoming[-1].balance if page.upcoming else None,
        bill=bill,
        cycle=shown_cycle,
        month=shown_month,
        can_set_days=can_set_days,
        can_pin=node.kind == "user"
        and not node.is_group
        and not node.account.closed_on
        and not node.account.contact_account
        and root.account.name in ("Assets", "Liabilities"),
        direct=node.account.balance - sum((c.account.balance for c in node.children), Decimal("0.00"))
        if node.postable and node.children
        else None,
        cards=shown_cards,
        notes=notes,
    )


# ---- the account form ---------------------------------------------------------------------------------------------


@dataclass
class AccountForm:
    """Where the account form starts: the account being edited (none for a new one), its type (or the one a new account
    was opened for: a type's own "+ Add account"), and the account types in the person's order for a new account to pick."""

    node: Node | None
    type: str | None
    types: list[tuple[str, str]]  # (key, name)


def _types(order: list[str]) -> list[tuple[str, str]]:
    return [(key, TYPE_NAMES[key]) for key in order]


def new_account_form(accounts: AccountService, type: str | None, order: list[str] | None = None) -> AccountForm:
    """The form for a new account: nothing is chosen until the person picks a type, unless the link says."""
    return AccountForm(
        node=None, type=type if type in TYPE_KEYS else None, types=_types(order or accounts.type_order())
    )


def edit_account_form(accounts: AccountService, account_id: UUID) -> AccountForm:
    """The form for an account the person made; it keeps its type. LookupError for one that is not theirs or not theirs to
    edit (a type itself, a root, Opening Balances, a person's account)."""
    _, node = load(accounts, account_id)
    if node.kind != "user" or node.account.type is None:
        raise LookupError("account not found")
    return AccountForm(node=node, type=node.account.type, types=[])
