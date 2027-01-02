"""What the view endpoints (/api/views) answer: one screen of the finode app each, shaped as that screen shows it."""

from datetime import date as Date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from .account import AccountMonth, AccountType, CardBill, CardCycle
from .category import CategorySplitRead
from .day import Day
from .entry import ExpenseShare, IncomeShare, Share
from .envelope import EnvelopeLine, EnvelopePart, EnvelopeSplitRead
from .report import NetWorthLine
from .shared_expense import ExpensePreview, SharedWithRead
from .shared_income import IncomePreview
from .transaction import RelatedRef

Kind = Literal["expense", "income", "transfer"]


class LinePartRead(BaseModel):
    """One piece of a row's second line (services/pages/transaction_rows.LinePart): `joint` goes before it (" · ", " to ",
    " · with "), then the `icon` of the account type or person it names, if any, then `text` ("HDFC Card (+1)")."""

    text: str
    joint: str
    icon: str | None


class RowRead(BaseModel):
    """One row of a list of transactions (services/pages/transaction_rows.TransactionRow)."""

    id: UUID
    date: Date
    title: str
    line: list[LinePartRead]
    amount: Decimal
    kind: Kind
    # An opening balance or an adjustment against the system's Opening Balances account.
    is_system: bool
    # One account's opening balance: several on one day fold into one row.
    is_opening: bool
    related: RelatedRef | None
    # The icon the row leads with (services/ledger/row_icon.py; finode/category_icons.py).
    icon: str
    # The colour the person picked for the category it leads with; null: the icon's own (category-icons.json).
    tint: str | None = None


class DayTotal(BaseModel):
    """What a day of the list spent, for a day with more than one entry."""

    date: Date
    spent: Decimal


class FilterSummary(BaseModel):
    """How many entries a filter found and, when they all go one way, what they come to ("spent" or "earned")."""

    count: int
    total: Decimal | None
    word: str


class UpcomingRead(BaseModel):
    """An entry dated ahead, as the "upcoming" card lists it."""

    id: UUID
    date: Date
    title: str
    line: list[LinePartRead]
    amount: Decimal
    income: bool
    # Spending ("−"), earning ("+") or a move between accounts (no sign).
    kind: Kind
    # The icon the row leads with (services/ledger/row_icon.py; finode/category_icons.py).
    icon: str
    # The colour the person picked for the category it leads with; null: the icon's own (category-icons.json).
    tint: str | None = None


class AppliedFilter(BaseModel):
    key: Literal["account", "category", "merchant", "tag"]
    label: str
    name: str


class MonthBarRead(BaseModel):
    """One bar of a page's months: the month and its figure."""

    # `YYYY-MM`.
    month: str
    amount: Decimal


class TransactionsView(BaseModel):
    """A page of the Transactions list for one month."""

    month: str
    is_current: bool
    rows: list[RowRead]
    days: list[DayTotal]
    total: int
    summary: FilterSummary | None
    upcoming: list[UpcomingRead]
    upcoming_total: Decimal | None
    error: str | None
    applied: list[AppliedFilter]
    # Only for a month with nothing in it, and no filter but a tag: the nearest day that has an entry (of that tag), the
    # latest before the month or else the first after it. Null then means that nothing is recorded at all.
    nearest: Date | None = None
    # What was spent each month (with a `kind`, what that kind came to), of what the filters match: every month from the
    # first entry to this one, and at least six, oldest first. Empty on later pages, and with no entry.
    months: list[MonthBarRead] = []


class FilterChoice(BaseModel):
    id: UUID
    name: str
    sub: str


class FilterOptions(BaseModel):
    accounts: list[FilterChoice]
    categories: list[FilterChoice]
    merchants: list[str]


class LineRead(BaseModel):
    """One side's line in a transaction's details."""

    name: str
    amount: Decimal
    posted_on: Date | None
    # The account behind it and its mark: its type's icon, `user` for a contact's, `flag` for Opening Balances. All three
    # are null on a category's line, which the entry's Categories part says (2026-12-23).
    account_id: UUID | None = None
    icon: str | None = None
    # The person whose account it is.
    contact_id: UUID | None = None
    # Whether its money is part of the budget (blue in the apps; grey when not).
    in_budget: bool = False


class ContactRef(BaseModel):
    id: UUID
    name: str


class TransactionDetails(BaseModel):
    """What the details sheet shows about one transaction."""

    row: RowRead
    from_label: str
    to_label: str
    from_lines: list[LineRead]
    to_lines: list[LineRead]
    comment: str | None
    tags: list[str]
    related_to: RowRead | None
    related: list[RowRead]
    # An entry made through a person (a loan, a shared bill, a settlement).
    contact: ContactRef | None
    # A loan, a borrowing or a bill shared with contacts: edited here too. Otherwise the contact's page looks after it.
    loan_like: bool
    with_names: list[str]
    # Who a bill you paid was shared with, and what each still owes you; null for anything else. The categories and the
    # envelopes below then split only your own share.
    shared_with: SharedWithRead | None
    source: str | None
    source_url: str | None
    external_id: str | None
    added_by: str | None
    changed_by: str | None
    # Its two parts (2026-12-20): categories (what the money was for) and envelopes (which part of the budget paid).
    categories: CategorySplitRead
    envelopes: EnvelopeSplitRead


class GlanceRead(BaseModel):
    """Home's budget at a glance for the month."""

    has_budget: bool
    left: Decimal
    spent: Decimal
    assigned: Decimal
    carried: Decimal
    of: Decimal
    percent: int
    pace: int | None


class StepRead(BaseModel):
    """A first step for a new person; the app knows where each `key` leads."""

    key: Literal["account", "spend", "budget"]
    title: str
    done: bool
    hint: str | None


class PaceRead(BaseModel):
    """Home's pace chart: what was spent by the end of each day, in thousandths of the chart's height, for the month
    (day 1 to today) and the month before (every day), and the budget's line (null without a budget)."""

    this_month: list[int]
    last_month: list[int]
    budget: int | None
    last_month_name: str
    # What the month before had spent by the same day, and the difference (negative: less this month).
    last_by_now: Decimal
    versus_last: Decimal


class SoonRowRead(BaseModel):
    """One row of Next 7 days: an entry dated ahead or a card's bill (`bill`)."""

    date: Date
    title: str
    amount: Decimal
    kind: Kind
    icon: str
    tint: str | None
    line: list[LinePartRead]
    bill: bool
    # The card, for a bill (Pay bill).
    account_id: UUID | None


class SoonRead(BaseModel):
    rows: list[SoonRowRead]
    # What leaves the Cash accounts (bank, cash, wallets), and what they will still hold afterwards.
    going_out: Decimal
    cash_after: Decimal


class ShareRead(BaseModel):
    """A part of Where it went: an envelope, or the rest together as Other (no id)."""

    envelope_id: UUID | None
    name: str
    # The colour of its piece of the bar: by its place in the list, not the envelope's own (it has none).
    tint: str
    amount: Decimal
    # Its share of the month's spending, in thousandths: the width of its piece of the bar.
    part: int


class WatchRead(BaseModel):
    """An envelope worth a look: short (`left` below zero) or nearly out; `spent` of `of`."""

    envelope_id: UUID
    name: str
    spent: Decimal
    of: Decimal
    left: Decimal


class InsightRead(BaseModel):
    """An envelope that spent `difference` less (`less`) or more than by the same day of `last_month_name`."""

    envelope_id: UUID
    name: str
    difference: Decimal
    less: bool
    last_month_name: str


class WorthRead(BaseModel):
    total: Decimal
    # Since the end of last month.
    change: Decimal


class HomeView(BaseModel):
    # What the top bar says on Home: "Good morning, Bijesh" (finode's clock, the first name from Settings).
    greeting: str
    month: str
    is_current: bool
    has_recorded: bool
    glance: GlanceRead
    # The month's spending, for a person with no budget yet.
    spent: Decimal
    # The first steps while some are left; null once all are done.
    steps: list[StepRead] | None
    steps_done: int
    steps_total: int
    # This month only: the days left (today included) and what is left to spend spread over them (whole units).
    days_left: int
    per_day: Decimal | None
    pace: PaceRead
    # This month only: Next 7 days (null for a past month).
    soon: SoonRead | None
    where: list[ShareRead]
    watch: list[WatchRead]
    insight: InsightRead | None
    # This month only, once there is an account.
    worth: WorthRead | None


class FormRow(BaseModel):
    """One row of the Add screen: what it shows (an account, a category or a contact) and, when it has one, its amount,
    the category of a payment into a loan or fund, and the day it posts."""

    choice: UUID | None
    amount: Decimal | None
    category_id: UUID | None
    posted_on: Date | None


class PickOptionRead(BaseModel):
    id: UUID
    label: str
    budget: bool
    balance: Decimal | None
    # A category's icon; none for an account.
    icon: str | None = None
    # The colour the person picked for the category; null: its icon's own (category-icons.json).
    tint: str | None = None


class PickGroupRead(BaseModel):
    """One group of the pickers, named for its type: Assets, Liabilities, Equity, Contacts, Income or Expenses."""

    title: str
    options: list[PickOptionRead]


class AccountTypeOption(BaseModel):
    """What a new account made from the Add screen's "New account" sheet can be: one of the account types."""

    key: AccountType
    name: str
    icon: str
    # Assets or Liabilities: the sheet offers the types of the side it was opened for.
    root: str


class EnvelopeOption(BaseModel):
    """An envelope the Add screen can choose, with what it holds before the entry on the form takes anything from it."""

    id: UUID
    label: str
    balance: Decimal


class UsualAccounts(BaseModel):
    """The accounts the person usually picks for each kind of entry, most used first: offered in one tap, none chosen."""

    expense: list[UUID]
    income: list[UUID]
    transfer_from: list[UUID]
    transfer_to: list[UUID]


class EntryFormView(BaseModel):
    """Where the Add screen starts, and what its pickers offer."""

    editing: bool
    kind: Literal["expense", "income", "transfer", "other"]
    date: Date
    total: Decimal | None
    payee: str
    payee_contact: ContactRef | None
    comment: str
    tags: list[str]
    related: RowRead | None
    from_rows: list[FormRow]
    to_rows: list[FormRow]
    # Money with a contact kept outside the budget (their Outside account): the form's Outside the budget switch.
    outside: bool = False
    # "split": a bill or an income shared with contacts, with the share below for its kind.
    mode: Literal["simple", "split"]
    # The contacts a bill or an income can be shared with (the active ones).
    contacts: list[ContactRef]
    expense_share: ExpenseShare
    income_share: IncomeShare
    # An entry another way of recording looks after (a settlement with a contact): their page opens instead.
    contact_page: UUID | None
    groups: list[PickGroupRead]
    account_types: list[AccountTypeOption]
    # The open envelopes (and a closed one the entry already uses), A to Z.
    envelopes: list[EnvelopeOption]
    # The envelopes the entry starts with: the ones an edited or repeated entry has.
    envelope_rows: list[EnvelopePart]
    usual_accounts: UsualAccounts


class SharePreviewAsk(BaseModel):
    """What the Split would save, as typed so far."""

    total: Decimal
    date: Day | None = None
    payee: str = ""
    share: Share


class SharePreview(BaseModel):
    """What a bill or an income shared with contacts would do: `expense` for a bill, `income` for an income."""

    kind: Literal["expense", "income"]
    expense: ExpensePreview | None = None
    income: IncomePreview | None = None


class AccountCard(BaseModel):
    """One account as a card on the Accounts page or a group's page: its name and balance, nothing said under them
    (the owner's choice, 2026-12-15: no bill, "No entries yet" or "No entry since" line)."""

    id: UUID
    name: str
    balance: Decimal
    # A card's or a loan's balance is what is owed: shown with "−".
    owed: bool
    closed: bool
    # Its type's icon (services/ledger/account_types.TYPE_ICONS); null for an account with no type.
    icon: str | None
    # Inside the budget (Cash, Credit): its type's icon is drawn blue; outside it (Reserve, Loan) grey (2026-12-14).
    in_budget: bool


class KindRow(BaseModel):
    """One row of cards on the Accounts page: one of the account types and its accounts."""

    name: str
    type: AccountType
    icon: str
    # Cash and Credit are the budget: their icon is drawn blue; Reserve and Loan grey (2026-12-14).
    in_budget: bool
    total: Decimal
    # A liability's total reads "owed".
    owed: bool
    # The part of `total` on contacts' accounts of this type (what they owe you, or you owe them): shown as one row,
    # Contacts, when it is not zero (the owner's choice, 2026-12-22).
    contacts: Decimal
    # Every account in it is closed: the row shows only with the closed accounts.
    all_closed: bool
    cards: list[AccountCard]


class AccountsView(BaseModel):
    # The hero card: net worth (every account at what was paid, contacts' included) and the sum behind it, with what
    # the Cash accounts hold and what is owed on the cards under it.
    net_worth: Decimal
    net_worth_lines: list[NetWorthLine]
    in_accounts: Decimal
    owed_on_cards: Decimal
    # The key under net worth (2026-12-14): the budget's accounts (Cash less Credit), drawn blue, and Reserve less Loan,
    # drawn grey. Contacts' accounts count with their type.
    in_budget: Decimal
    outside_budget: Decimal
    kinds: list[KindRow]
    # Some accounts are closed: "Load more" shows them.
    has_closed: bool


class RegisterRowRead(BaseModel):
    """One entry on an account's or a category's own page (services/pages/transaction_rows.RegisterRow)."""

    id: UUID
    date: Date
    title: str
    sub: str
    related: RelatedRef | None
    amount: Decimal
    # Money coming in: green, with "+".
    inflow: bool
    # Money going out: "−".
    outflow: bool
    # The account's running balance (none on a category's page).
    balance: Decimal | None
    # The icon the row leads with; none on a category's page (its header shows it once).
    icon: str | None = None
    # The colour the person picked for the category it leads with; null: the icon's own (category-icons.json).
    tint: str | None = None


class AccountView(BaseModel):
    """An account's (or a group's) own page."""

    id: UUID
    name: str
    # Its type's icon; null for Opening Balances and the like.
    icon: str | None
    details: str | None
    badge: Literal["system", "closed"] | None
    sub: str
    closed_on: Date | None
    balance: Decimal
    # The balance the entries dated ahead leave.
    balance_after: Decimal | None
    # Part of a group's balance posted to the group itself.
    direct: Decimal | None
    bill: CardBill | None
    # A card with its bill days: the billing cycle shown (`?cycle=`), whose entries are the ones listed.
    cycle: CardCycle | None
    # Every other account of one's own or a contact's: the month shown (`?month=`), whose entries are the ones listed.
    month: AccountMonth | None
    # How many entries up to today there are in all (in the cycle or the month shown).
    total: int
    # Something left to pay, due within cards.DUE_SOON_DAYS (not yet overdue): the due line turns amber.
    bill_soon: bool
    can_set_days: bool
    is_group: bool
    has_children: bool
    cards: list[AccountCard]
    can_edit: bool
    postable: bool
    new_transaction_url: str | None
    upcoming: list[UpcomingRead]
    upcoming_total: Decimal | None
    entries: list[RegisterRowRead]
    has_more: bool
    next_offset: int
    # For a month or a cycle with nothing in it: the nearest day the account has an entry on (in a cycle, the day the
    # card posts it), the latest before it or else the earliest after; null with entries, or when it never had one.
    nearest: Date | None = None
    # With a month: the balance at every month's end (what is owed, for a loan or a card), from the first entry's to this
    # one, and at least six, oldest first. Empty on later pages, and with no entry. A card's bars are its `cycle.cycles`.
    months: list[MonthBarRead] = []


class CategoryRowRead(BaseModel):
    """One row of the Categories page: a category's name, icon and colour; no figures. `built_in` (the
    built-in Uncategorised) cannot be deleted."""

    id: UUID
    name: str
    icon: str
    # The colour the person picked for the category; null: its icon's own (category-icons.json).
    tint: str | None = None
    built_in: bool


class CategoriesView(BaseModel):
    tab: Literal["expense", "income"]
    rows: list[CategoryRowRead]


class CategoryBudgetRead(BaseModel):
    """An Expense category's budget in the month, as its page shows it: what is left (`available`), the bar, and what was
    spent (`activity`) of what there was to spend (`of`). Kept only for
    `CategoryView.budget`, which older apps read."""

    assigned: Decimal
    activity: Decimal
    available: Decimal
    of: Decimal | None
    percent: int
    over: bool


class CategoryView(BaseModel):
    """A category's own page for one month."""

    id: UUID
    name: str
    icon: str
    # The colour the person picked for the category; null: its icon's own (category-icons.json).
    tint: str | None = None
    kind: Literal["expense", "income"]
    built_in: bool
    closed_on: Date | None
    month: str
    is_current: bool
    # The category's month.
    total: Decimal
    can_delete: bool
    # Where the bar's "+" starts an entry on this page (for this category, coming back here); none once it is closed.
    new_transaction_url: str | None
    entries: list[RegisterRowRead]
    # For a month with nothing in it: the nearest day, up to today, that has an entry, the latest before the month or
    # else the earliest after; null with entries, or when the category never had one.
    nearest: Date | None = None
    # What was spent (or earned) each month, from the first entry's to this one, and at least six, oldest first;
    # empty with no entry.
    months: list[MonthBarRead] = []
    # Always none since the monthly budget went (2026-12-19); kept so older apps still read the page.
    budget: CategoryBudgetRead | None


class AccountTypeChoice(BaseModel):
    """One of the account types a new account can be (the form's switcher)."""

    key: AccountType
    name: str
    icon: str


class AccountFormView(BaseModel):
    editing: bool
    name: str
    details: str | None
    balance: Decimal | None
    # The account's type, or the one a new account was opened for; null until the person picks one.
    type: AccountType | None
    # The four types in the person's order (empty when editing: an account keeps its type).
    types: list[AccountTypeChoice]
    statement_day: int | None
    due_day: int | None
    bill_rounding: Literal["none", "nearest", "up"]


class CategoryFormView(BaseModel):
    editing: bool
    kind: Literal["expense", "income"]
    name: str
    # Its icon; none for a new category until one is chosen.
    icon: str | None = None
    # The built-in Uncategorised keeps its icon: the form offers no choice.
    icon_fixed: bool = False
    # The colour picked, or null: its icon's own. The form offers these (category_icons.TINTS), "Icon's colour" first.
    tint: str | None = None
    tints: list[str] = []


class WaitingSummaryRead(BaseModel):
    """Entries saved without a category (services/ledger/categorise.py): how many, and what they spent and earned."""

    count: int
    spent: Decimal
    earned: Decimal


class TodoBill(BaseModel):
    account_id: UUID
    # The card's own name: "Visa" for Liabilities:Credit:Visa.
    name: str
    bill: Decimal
    due_date: Date
    # Negative once overdue.
    days_to_due: int


class TodoView(BaseModel):
    count: int
    card_bills: list[TodoBill]
    # The next bill to pay that is not close enough to need anyone yet.
    next_bill: TodoBill | None = None


class ComingRowRead(BaseModel):
    title: str
    line: list[LinePartRead]
    amount: Decimal
    income: bool
    # Spending ("−"), earning ("+") or a move between accounts (no sign).
    kind: Kind
    # The entry dated ahead.
    transaction_id: UUID
    # The icon the row leads with (services/ledger/row_icon.py; finode/category_icons.py).
    icon: str
    # The colour the person picked for the category it leads with; null: the icon's own (category-icons.json).
    tint: str | None = None


class ComingDayRead(BaseModel):
    date: Date
    # Only when every row goes one way and there is more than one.
    total: Decimal | None
    rows: list[ComingRowRead]


class ComingUpView(BaseModel):
    through: Date
    count: int
    total: Decimal | None
    days: list[ComingDayRead]


# ---- Contacts ---------------------------------------------------------------------------------------------------------


class ShowChoice(BaseModel):
    key: str
    name: str


class ContactRowRead(BaseModel):
    id: UUID
    name: str
    # "Nothing yet", "Settled up", "Even · ₹50.00 each way", "Last 2 Nov", "Archived"
    sub: str
    # Above zero they owe you.
    net: Decimal


class ContactsView(BaseModel):
    show: Literal["all", "owed", "owe", "archived"]
    shows: list[ShowChoice]
    has_archived: bool
    # Whether there is anyone not archived.
    everyone: bool
    owed_total: Decimal
    owe_total: Decimal
    # The two apart, unsigned: the head's figure.
    difference: Decimal
    # What the head says: "Owed to you", "You owe" or "Everything is settled".
    label: str
    rows: list[ContactRowRead]


class OpenRowRead(BaseModel):
    transaction_id: UUID
    # "Loan", "Dinner", "Opening balance"
    name: str
    date: Date
    # "they owe you" / "you owe them": only when the person is owed both ways.
    who: str | None
    # What was paid back and of what, when part of it was.
    settled: Decimal | None
    original: Decimal
    outstanding: Decimal
    receivable: bool
    # Owed outside the budget (a large loan) rather than inside it.
    outside: bool = False


class ActivityRowRead(BaseModel):
    transaction_id: UUID
    # "Loan", "Paid back", "Dinner", "Evened out"
    title: str
    date: Date
    # What follows the day: "their share", "their part", "received for you", or the entry's note.
    sub: str | None
    amount: Decimal
    # Money that came to you (a settlement or a gift from them): green.
    income: bool
    # Done with what is owed outside the budget.
    outside: bool = False


class ContactView(BaseModel):
    id: UUID
    name: str
    phone: str | None
    email: str | None
    notes: str | None
    archived: bool
    # Inside the budget: what they owe you, what you owe them.
    receivable: Decimal
    payable: Decimal
    # The same outside the budget (a large loan).
    receivable_outside: Decimal = Decimal(0)
    payable_outside: Decimal = Decimal(0)
    # Each side on its own (above zero they owe you), for the hero's line when anything is owed outside the budget.
    inside_net: Decimal = Decimal(0)
    outside_net: Decimal = Decimal(0)
    net: Decimal
    open: list[OpenRowRead]
    activity: list[ActivityRowRead]
    # How many older entries are not listed.
    more_activity: int


class ContactEntryView(BaseModel):
    transaction_id: UUID
    title: str
    date: Date
    amount: Decimal
    # The lines under the title, in order.
    notes: list[str]
    # An opening balance can be edited; everything but an evened-out entry can be reversed.
    can_edit: bool
    can_reverse: bool


class ForgiveFormView(BaseModel):
    """Where the Forgive form starts: who owes whom and how much (the amount it offers), today, and the categories it
    may go under: Expense ones to let go of what they owe you, Income ones when they let you off."""

    contact_name: str
    # Who owes whom now; null when nothing is owed either way (there is nothing to forgive).
    direction: Literal["receivable", "payable"] | None
    owed: Decimal
    date: Date
    categories: list[PickGroupRead]
    # What is owed outside the budget: it is let go outside it, with no category (`categories` is empty).
    outside: bool = False


class OpeningFormView(BaseModel):
    contact_name: str
    editing: bool
    direction: Literal["receivable", "payable"]
    amount: Decimal | None
    date: Date
    description: str
    # What was already paid back (editing only): the amount can't go below it and the direction can't change.
    paid: Decimal | None
    # Owed outside the budget rather than inside it (chosen when it is made; it stays so).
    outside: bool = False


class EnvelopeRowRead(BaseModel):
    """One envelope on the Envelopes page (services/budget/envelope.py): what is in it, and its last fill or spend."""

    envelope_id: UUID
    name: str
    balance: Decimal
    short: bool
    # What moving in would make it not short (0 when it is not short).
    to_cover: Decimal = Decimal("0.00")
    # Credit Dues only: what is owed on Credit accounts, which it should hold.
    owed: Decimal | None = None
    # "fill" or "spend", its amount and day; none when nothing happened in it yet.
    last_kind: str | None = None
    last_amount: Decimal | None = None
    last_date: Date | None = None


class EnvelopesView(BaseModel):
    """The Envelopes page: Unallocated as the hero, the short envelopes (each with Cover), then the others."""

    unallocated: Decimal
    cash: Decimal
    in_envelopes: Decimal
    short_total: Decimal
    # Nothing was ever put in an envelope: a short welcome.
    show_intro: bool
    has_budget_accounts: bool
    short: list[EnvelopeRowRead]
    rows: list[EnvelopeRowRead]
    # finode's own Credit Dues: money kept for what is owed on Credit accounts (`owed`). Short, with `to_cover`, when
    # money was moved out of it; never in `short` or `rows` (those are offered in an entry's split). None without a
    # Credit account.
    credit: EnvelopeRowRead | None = None
    to_categorise: WaitingSummaryRead
    # Entries whose money left the budget and is not all in envelopes yet, and how much waits (services/budget/envelope.py).
    to_file: int = 0
    to_file_total: Decimal = Decimal(0)
    # Entries to sort (2026-12-20): those not all in envelopes or with a part on no category, counted once.
    to_sort: int = 0


class ToSortEntryRead(BaseModel):
    """An entry that waits to be sorted: its row, what of its money that left the budget is in no envelope, and what
    of its expense or income has no category (`kind` says which)."""

    row: RowRead
    envelope_left: Decimal
    category_left: Decimal
    kind: Literal["expense", "income", "none"]


class ToSortView(BaseModel):
    """The To sort list (2026-12-20): entries not all in envelopes or not all categorised, newest first (up to 50)."""

    count: int
    # What is in no envelope across them, and how many have something with no category.
    envelope_total: Decimal
    uncategorised: int
    entries: list[ToSortEntryRead]


class EnvelopeMonth(BaseModel):
    """One month of an envelope. What is in it carries on from month to month: a month starts with what the last one
    left. For Credit Dues, filled is what was kept for new debts and moved in, spent what was repaid."""

    # `YYYY-MM`.
    month: str
    # This month: it ends today.
    current: bool
    opening: Decimal
    # opening + filled - spent - moved_out.
    closing: Decimal
    filled: Decimal
    spent: Decimal
    moved_out: Decimal


class EnvelopeView(BaseModel):
    """One envelope's page: its row as it stands today, the month shown (`?month=`) and that month's part of the
    register (newest first)."""

    envelope: EnvelopeRowRead
    month: EnvelopeMonth
    closed: bool
    # finode's own (Credit Dues): money moves in and out of it, but it is never renamed, closed, merged or deleted.
    system: bool = False
    lines: list[EnvelopeLine]
    # For a month with nothing in it: the nearest day, up to today, the envelope has a line on, the latest before the
    # month or else the earliest after; null with lines, or when nothing ever went in or out.
    nearest: Date | None = None
    # What was spent from it each month (repaid, for Credit Dues), from the first line's to this one, and at least six,
    # oldest first; empty with none.
    months: list[MonthBarRead] = []
    # Every other open envelope, for the Move sheet (with what is in each).
    others: list[EnvelopeRowRead]
    # Credit Dues, for the Move sheet of the person's envelopes (none on its own page, or without it).
    credit: EnvelopeRowRead | None = None
