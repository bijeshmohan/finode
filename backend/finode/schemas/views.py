"""What the view endpoints (/api/views) answer: one screen of the finode app each, shaped as that screen shows it."""

from datetime import date as Date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from .account import AccountMonth, AccountType, CardBill, CardCycle
from .category import CategoryKindName
from .contact_link import LinkStatus, ProposalRead
from .day import Day
from .entry import ExpenseShare, IncomeShare, Share
from .envelope import EnvelopeLine
from .report import NetWorthLine
from .shared_expense import ExpensePreview
from .shared_income import IncomePreview
from .todo import TodoRule
from .transaction import RelatedRef

Kind = Literal["expense", "income", "transfer"]


class LinePartRead(BaseModel):
    """One piece of a row's second line (services/transaction_rows.LinePart): `joint` goes before it (" · ", " to ",
    " · with "), then the `icon` of the account type or person it names, if any, then `text` ("HDFC Card (+1)")."""

    text: str
    joint: str
    icon: str | None


class RowRead(BaseModel):
    """One row of a list of transactions (services/transaction_rows.TransactionRow)."""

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
    recurring: bool
    # The icon the row leads with (services/row_icon.py; finode/category_icons.py).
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
    # The icon the row leads with (services/row_icon.py; finode/category_icons.py).
    icon: str
    # The colour the person picked for the category it leads with; null: the icon's own (category-icons.json).
    tint: str | None = None


class AppliedFilter(BaseModel):
    key: Literal["account", "category", "merchant", "tag"]
    label: str
    name: str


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


class PersonRef(BaseModel):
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
    person: PersonRef | None
    # A loan, a borrowing or a bill shared with people: edited here too. Otherwise the person's page looks after it.
    loan_like: bool
    with_names: list[str]
    source: str | None
    source_url: str | None
    external_id: str | None
    added_by: str | None
    changed_by: str | None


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
    """One row of Next 7 days: an entry dated ahead, a recurring rule's next time, or a card's bill (`bill`)."""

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
    """A part of Where it went: a category, or the rest together as Other (no id)."""

    category_id: UUID | None
    name: str
    icon: str
    tint: str | None
    amount: Decimal
    # Its share of the month's spending, in thousandths: the width of its piece of the bar.
    part: int


class WatchRead(BaseModel):
    """A category worth a look: overspent (`left` below zero) or nearly out; `spent` of `of`."""

    category_id: UUID
    name: str
    icon: str
    tint: str | None
    spent: Decimal
    of: Decimal
    left: Decimal


class InsightRead(BaseModel):
    """A category that spent `difference` less (`less`) or more than by the same day of `last_month_name`."""

    category_id: UUID
    name: str
    icon: str
    tint: str | None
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
    """One row of the Add screen: what it shows (an account, a category or a person) and, when it has one, its amount,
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
    """One group of the pickers, named for its type: Assets, Liabilities, Equity, People, Income or Expenses."""

    title: str
    options: list[PickOptionRead]


class AccountTypeOption(BaseModel):
    """What a new account made from the Add screen's "New account" sheet can be: one of the account types."""

    key: AccountType
    name: str
    icon: str
    # Assets or Liabilities: the sheet offers the types of the side it was opened for.
    root: str


class EntryFormView(BaseModel):
    """Where the Add screen starts, and what its pickers offer."""

    editing: bool
    kind: Literal["expense", "income", "transfer", "other"]
    date: Date
    total: Decimal | None
    payee: str
    payee_person: PersonRef | None
    comment: str
    tags: list[str]
    related: RowRead | None
    from_rows: list[FormRow]
    to_rows: list[FormRow]
    # Money with a person kept outside the budget (their Outside account): the form's Outside the budget switch.
    outside: bool = False
    # "split": a bill or an income shared with people, with the share below for its kind.
    mode: Literal["simple", "split"]
    # The people a bill or an income can be shared with (the active ones).
    people: list[PersonRef]
    expense_share: ExpenseShare
    income_share: IncomeShare
    # An entry another way of recording looks after (a settlement with a person): their page opens instead.
    person_page: UUID | None
    groups: list[PickGroupRead]
    account_types: list[AccountTypeOption]


class SharePreviewAsk(BaseModel):
    """What the Split would save, as typed so far."""

    total: Decimal
    date: Day | None = None
    payee: str = ""
    share: Share


class SharePreview(BaseModel):
    """What a bill or an income shared with people would do: `expense` for a bill, `income` for an income."""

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
    pinned: bool
    # Its type's icon (services/account_types.TYPE_ICONS); null for an account with no type.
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
    # Every account in it is closed: the row shows only with the closed accounts.
    all_closed: bool
    cards: list[AccountCard]


class AccountsView(BaseModel):
    # The hero card: net worth (every account at what was paid, people's included) and the sum behind it, with what
    # the Cash accounts hold and what is owed on the cards under it.
    net_worth: Decimal
    net_worth_lines: list[NetWorthLine]
    in_accounts: Decimal
    owed_on_cards: Decimal
    # The key under net worth (2026-12-14): the budget's accounts (Cash less Credit), drawn blue, and Reserve less Loan,
    # drawn grey. People's accounts are in neither.
    in_budget: Decimal
    outside_budget: Decimal
    pinned: list[AccountCard]
    kinds: list[KindRow]
    # Some accounts are closed: "Load more" shows them.
    has_closed: bool


class RegisterRowRead(BaseModel):
    """One entry on an account's or a category's own page (services/transaction_rows.RegisterRow)."""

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
    # A Cash account: the month shown (`?month=`), whose entries are the ones listed.
    month: AccountMonth | None
    # Something left to pay, due within cards.DUE_SOON_DAYS (not yet overdue): the due line turns amber.
    bill_soon: bool
    can_set_days: bool
    is_group: bool
    has_children: bool
    cards: list[AccountCard]
    can_pin: bool
    pinned: bool
    can_edit: bool
    postable: bool
    new_transaction_url: str | None
    upcoming: list[UpcomingRead]
    upcoming_total: Decimal | None
    entries: list[RegisterRowRead]
    has_more: bool
    next_offset: int


class CategoryRowRead(BaseModel):
    """One row of the Categories page: a category and its note (the row's second line); no figures. `built_in` (the
    built-in Uncategorised) cannot be deleted: its sheet offers no Delete."""

    id: UUID
    name: str
    icon: str
    # The colour the person picked for the category; null: its icon's own (category-icons.json).
    tint: str | None = None
    details: str | None
    built_in: bool


class CategoriesView(BaseModel):
    tab: Literal["expense", "income"]
    rows: list[CategoryRowRead]


class CategoryBudgetRead(BaseModel):
    """A spending category's budget in the month, as its page shows it: what is left (`available`), the bar, and what was
    spent (`activity`) of what there was to spend (`of`), read as a Budgets row reads (services/budget_view.reading)."""

    assigned: Decimal
    activity: Decimal
    available: Decimal
    overspent_last_month: Decimal
    of: Decimal | None
    percent: int
    over: bool


class CategoryRef(BaseModel):
    id: UUID
    name: str


class CategoryView(BaseModel):
    """A category's own page for one month."""

    id: UUID
    name: str
    icon: str
    # The colour the person picked for the category; null: its icon's own (category-icons.json).
    tint: str | None = None
    details: str | None
    kind: Literal["spending", "earning"]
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
    # A spending category's budget that month (assigned and moved from the page); none for an earning one.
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
    kind: Literal["spending", "earning"]
    name: str
    details: str | None
    # Its icon; none for a new category until one is chosen.
    icon: str | None = None
    # The built-in Uncategorised keeps its icon: the form offers no choice.
    icon_fixed: bool = False
    # The colour picked, or null: its icon's own. The form offers these (category_icons.TINTS), "Icon's colour" first.
    tint: str | None = None
    tints: list[str] = []


class BudgetRowRead(BaseModel):
    """One row of the Budgets page (services/budget_view): a category, what was spent (`activity`) of what there was to
    spend (`of`), and how far its bar runs."""

    category_id: UUID
    name: str
    assigned: Decimal
    activity: Decimal
    available: Decimal
    overspent_last_month: Decimal
    # What there was to spend (assigned plus carried in, never below zero); none when nothing is assigned, spent or left.
    of: Decimal | None
    # How far the bar runs (100 when over).
    percent: int
    over: bool
    icon: str
    # The colour the person picked for the category; null: its icon's own (category-icons.json).
    tint: str | None = None


class BudgetSum(BaseModel):
    """What Ready to assign is made of (the "i")."""

    money_in_accounts: Decimal
    reserved_for_cards: Decimal
    available: Decimal
    assigned_to_later_months: Decimal


class WaitingSummaryRead(BaseModel):
    """Entries saved without a category (services/categorise.py): how many, and what they spent and earned."""

    count: int
    spent: Decimal
    earned: Decimal


class WaitingEntryRead(BaseModel):
    """An entry that waits for a category: its row, the kind of category it takes, what waits, and the categories its
    payee went to before (most used first)."""

    row: RowRead
    kind: CategoryKindName
    amount: Decimal
    suggested: list[UUID]


class CategoryChipRead(BaseModel):
    id: UUID
    name: str
    kind: CategoryKindName
    icon: str
    tint: str | None = None


class ToCategoriseView(BaseModel):
    """The Categorise sheet: the entries that wait for a category, newest first, and every open category, most used
    first."""

    summary: WaitingSummaryRead
    entries: list[WaitingEntryRead]
    categories: list[CategoryChipRead]


class BudgetView(BaseModel):
    month: str
    is_current: bool
    # How far through the month today is (the current month only).
    pace: int | None
    ready_to_assign: Decimal
    sum: BudgetSum
    # What copying last month's amounts would assign (zero: nothing to copy).
    copyable: Decimal
    # A short welcome until the first amount is assigned.
    show_intro: bool
    has_budget_accounts: bool
    # More spent than there was to spend in all the categories together.
    overspent: Decimal
    rows: list[BudgetRowRead]
    # Entries saved without a category, to be filed (the card at the top; none when nothing waits).
    to_categorise: WaitingSummaryRead


class MoveLine(BaseModel):
    category_id: UUID
    name: str
    available: Decimal


class BudgetMoveView(BaseModel):
    month: str
    source: UUID | None
    lines: list[MoveLine]


# ---- the to-do bell, Coming up, Recurring --------------------------------------------------------------------------


class TodoBill(BaseModel):
    account_id: UUID
    # The card's own name: "Visa" for Liabilities:Credit:Visa.
    name: str
    bill: Decimal
    due_date: Date
    # Negative once overdue.
    days_to_due: int


class CategoryChoice(BaseModel):
    id: UUID
    # "Food › Dining"
    path: str


class TodoView(BaseModel):
    count: int
    card_bills: list[TodoBill]
    failing_rules: list[TodoRule]


class ComingRowRead(BaseModel):
    title: str
    line: list[LinePartRead]
    amount: Decimal
    income: bool
    # Spending ("−"), earning ("+") or a move between accounts (no sign).
    kind: Kind
    # A rule's occurrence (not recorded yet) or an entry dated ahead: one of the two.
    recurring_id: UUID | None
    transaction_id: UUID | None
    # The icon the row leads with (services/row_icon.py; finode/category_icons.py).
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


class RuleRowRead(BaseModel):
    id: UUID
    # The payee, else the name of where the money goes.
    title: str
    amount: Decimal
    # "Every month", "Every 2 weeks"
    schedule: str
    status: Literal["active", "paused", "ended", "error"]
    next_date: Date
    last_error: str | None


class RecurringView(BaseModel):
    # Active rules and those that could not be recorded.
    live: list[RuleRowRead]
    # Paused and ended ones.
    stopped: list[RuleRowRead]


class FrequencyChoice(BaseModel):
    # "monthly"
    value: str
    # "month": one of them ("Every month", "Every 2 months")
    name: str


class RecurringFormView(BaseModel):
    """Where the recurring form starts: the rule's rows as the Add screen shows them (no posting day, no people), its
    schedule, and for a rule being edited where it stands."""

    editing: bool
    kind: Literal["expense", "income", "transfer", "other"]
    total: Decimal | None
    payee: str
    comment: str
    tags: list[str]
    from_rows: list[FormRow]
    to_rows: list[FormRow]
    groups: list[PickGroupRead]
    account_types: list[AccountTypeOption]
    frequency: str
    every: int
    start_date: Date
    end_date: Date | None
    frequencies: list[FrequencyChoice]
    # A rule being edited:
    status: Literal["active", "paused", "ended", "error"] | None = None
    schedule: str | None = None
    active: bool | None = None
    next_date: Date | None = None
    last_date: Date | None = None
    skipped_date: Date | None = None
    last_error: str | None = None


# ---- People ---------------------------------------------------------------------------------------------------------


class ShowChoice(BaseModel):
    key: str
    name: str


class PersonRowRead(BaseModel):
    id: UUID
    name: str
    # "Nothing yet", "Settled up", "Even · ₹50.00 each way", "Last 2 Nov", "Archived"
    sub: str
    # Above zero they owe you.
    net: Decimal


class PeopleView(BaseModel):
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
    rows: list[PersonRowRead]
    # Shared bills linked people sent you, waiting for your answer.
    waiting: int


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


class PersonView(BaseModel):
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
    # Whether they are linked with you on finode, invited, or blocked.
    link: LinkStatus
    # Shared bills they sent you on finode, waiting for your answer, oldest first.
    waiting: list[ProposalRead]


class PersonEntryView(BaseModel):
    transaction_id: UUID
    title: str
    date: Date
    amount: Decimal
    # The lines under the title, in order.
    notes: list[str]
    # An opening balance can be edited; everything but an evened-out entry can be reversed.
    can_edit: bool
    can_reverse: bool
    # A bill shared with this person alone, while linked: it can be sent to them (`can_send`) or was (`sent`).
    send: Literal["can_send", "sent"] | None = None


class ProposalFormView(BaseModel):
    """Where accepting a shared bill starts: the bill in your terms, your spending categories, and (only when you paid
    some of it) your accounts to say which one."""

    proposal: ProposalRead
    categories: list[PickGroupRead]
    accounts: list[PickGroupRead]


class ForgiveFormView(BaseModel):
    """Where the Forgive form starts: who owes whom and how much (the amount it offers), today, and the categories it
    may go under: spending ones to let go of what they owe you, earning ones when they let you off."""

    person_name: str
    # Who owes whom now; null when nothing is owed either way (there is nothing to forgive).
    direction: Literal["receivable", "payable"] | None
    owed: Decimal
    date: Date
    categories: list[PickGroupRead]
    # What is owed outside the budget: it is let go outside it, with no category (`categories` is empty).
    outside: bool = False


class OpeningFormView(BaseModel):
    person_name: str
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
    """One envelope on the Envelopes page (services/envelope.py): what is in it, its last fill or spend for the second
    line, and how far its bar runs (what is left of the last fill)."""

    category_id: UUID
    name: str
    icon: str
    tint: str | None = None
    balance: Decimal
    short: bool
    # "fill" or "spend", its amount and day; none when nothing happened in it yet.
    last_kind: str | None = None
    last_amount: Decimal | None = None
    last_date: Date | None = None
    # What is left of the last fill, 0 to 100 (none: never filled).
    percent: int | None = None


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
    to_categorise: WaitingSummaryRead


class EnvelopeView(BaseModel):
    """One envelope's page: its row, this month's fills, spending and moves out, and the register (newest first)."""

    envelope: EnvelopeRowRead
    filled_this_month: Decimal
    spent_this_month: Decimal
    moved_out_this_month: Decimal
    closed: bool
    lines: list[EnvelopeLine]
    # Every other open envelope, for the Move sheet (with what is in each).
    others: list[EnvelopeRowRead]
