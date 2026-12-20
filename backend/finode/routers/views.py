"""JSON API for the finode app's screens (`/api/views`): one call answers what one screen shows, built from the
server's own rows (services/transaction_rows.py), so the app works out nothing the server already knows."""

import calendar
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from typing import cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import ValidationError

from ..auth.identity import require_authenticated_user
from ..category_icons import TINTS
from ..clock import local_now, local_today
from ..dependencies import (
    Accounts,
    Budget,
    Categories,
    Categorise,
    ComingUp,
    Contacts,
    ContactSummaries,
    Envelopes,
    Links,
    Obligations,
    Profiles,
    Proposals,
    Recurring,
    Reports,
    SharedExpenses,
    SharedIncomes,
    Todo,
    Transactions,
    Transfers,
)
from ..formatting import grouping_for, money
from ..repositories.transaction import SYSTEM_PAYEES
from ..schemas.account import AccountType
from ..schemas.budget import BudgetLine
from ..schemas.category import CategoryKindName
from ..schemas.entry import EntryForm, ExpenseShare
from ..schemas.envelope import EnvelopeRead
from ..schemas.report import NetWorthLine
from ..schemas.views import (
    AccountCard,
    AccountFormView,
    AccountsView,
    AccountTypeChoice,
    AccountTypeOption,
    AccountView,
    ActivityRowRead,
    AppliedFilter,
    CategoriesView,
    CategoryBudgetRead,
    CategoryChipRead,
    CategoryFormView,
    CategoryRowRead,
    CategoryView,
    ComingDayRead,
    ComingRowRead,
    ComingUpView,
    DayTotal,
    EntryFormView,
    EnvelopeRowRead,
    EnvelopesView,
    EnvelopeView,
    FilterChoice,
    FilterOptions,
    FilterSummary,
    ForgiveFormView,
    FormRow,
    FrequencyChoice,
    GlanceRead,
    HomeView,
    InsightRead,
    KindRow,
    LinePartRead,
    LineRead,
    OpeningFormView,
    OpenRowRead,
    PaceRead,
    PeopleView,
    PersonEntryView,
    PersonRef,
    PersonRowRead,
    PersonView,
    PickGroupRead,
    PickOptionRead,
    ProposalFormView,
    RecurringFormView,
    RecurringView,
    RegisterRowRead,
    RowRead,
    RuleRowRead,
    SharePreview,
    SharePreviewAsk,
    ShareRead,
    ShowChoice,
    SoonRead,
    SoonRowRead,
    StepRead,
    ToCategoriseView,
    TodoBill,
    TodoView,
    ToFileEntryRead,
    ToFileView,
    ToSortEntryRead,
    ToSortView,
    TransactionDetails,
    TransactionsView,
    UpcomingRead,
    WaitingEntryRead,
    WaitingSummaryRead,
    WatchRead,
    WorthRead,
)
from ..services import budget_view, cards
from ..services import people_view as people_view_service
from ..services.account_tree import Node, build_tree
from ..services.account_types import (
    BUDGET_KEYS,
    MONEY_KEYS,
    TYPE_ICONS,
    TYPE_KEYS,
    TYPE_NAMES,
    TYPE_ROOTS,
    type_icon,
)
from ..services.accounts_view import (
    AccountForm,
    account_page,
    accounts_page,
    edit_account_form,
    new_account_form,
)
from ..services.budget import BudgetError
from ..services.categories_view import TABS, categories_page, category_form, category_page
from ..services.categorise import WaitingSummary
from ..services.coming_up_view import coming_days
from ..services.entry_form import EditStart, EntryStart, edit_start, new_start
from ..services.entry_share import expense_create, expense_start, income_create, income_start
from ..services.envelope import ZERO, EnvelopeError
from ..services.home import greeting, home_view
from ..services.pickers import (
    category_groups,
    people_group,
    posting_groups,
)
from ..services.recurring_form import FREQUENCIES, form_start
from ..services.recurring_view import RuleRow, rule_rows
from ..services.recurring_view import status as rule_status
from ..services.schedule import describe
from ..services.transaction_rows import (
    PAGE_SIZE,
    AccountIndex,
    LinePart,
    ListFilters,
    RegisterRow,
    TransactionRow,
    day_totals,
    filter_options,
    list_rows,
    month_list,
    to_row,
    transaction_details,
)
from ..services.validation import validation_message
from .contact_utils import refused

router = APIRouter(prefix="/views", tags=["views"], dependencies=[Depends(require_authenticated_user)])


def parse_month(month: str, today: date) -> date:
    """The first of a `YYYY-MM` month, never one that has not started (this month for anything else)."""
    this_month = today.replace(day=1)
    try:
        when = date.fromisoformat(f"{month}-01") if month else this_month
    except ValueError:
        when = this_month
    return min(when, this_month)


def parts_read(line: list[LinePart]) -> list[LinePartRead]:
    return [LinePartRead(text=p.text, joint=p.joint, icon=p.icon) for p in line]


def row_read(row: TransactionRow) -> RowRead:
    t = row.transaction
    return RowRead(
        id=t.id,
        date=t.date,
        title=row.title,
        line=parts_read(row.line),
        amount=row.amount,
        kind=row.kind,
        is_system=row.is_system,
        is_opening=row.is_opening,
        related=row.related,
        recurring=row.recurring,
        icon=row.icon,
        tint=row.tint,
    )


def days_of(rows: list[TransactionRow]) -> list[DayTotal]:
    return [DayTotal(date=day, spent=spent) for day, spent in day_totals(rows).items()]


def _index(accounts: Accounts, categories: Categories) -> AccountIndex:
    return AccountIndex.build(accounts.list(), categories.list(include_closed=True))


@router.get("/transactions", response_model=TransactionsView)
def transactions_view(
    accounts: Accounts,
    categories: Categories,
    transactions: Transactions,
    recurring: Recurring,
    month: str = "",
    account: str = "",
    category: str = "",
    merchant: str = "",
    tag: str = "",
    q: str = "",
    kind: str = "",
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=PAGE_SIZE, ge=1, le=100),
):
    """A page of one month's entries for the Transactions screen, newest first up to today (a day is never split between
    pages: the next page starts at `offset + len(rows)`). With an account, category, merchant or tag filter, `summary`
    adds up everything that matches; on the first page of the current month, `upcoming` lists what is dated ahead."""
    recurring.catch_up()  # record what has fallen due before the list is read
    today = local_today()
    filters = ListFilters(account, category, merchant, tag, q, kind)
    found = month_list(
        transactions, _index(accounts, categories), parse_month(month, today), today, filters, offset, limit
    )
    return TransactionsView(
        month=found.when.strftime("%Y-%m"),
        is_current=found.is_current,
        rows=[row_read(r) for r in found.rows],
        days=days_of(found.rows),
        total=found.total,
        summary=FilterSummary(count=found.summary.count, total=found.summary.total, word=found.summary.word)
        if found.summary
        else None,
        upcoming=[
            UpcomingRead(
                id=u.transaction_id,
                date=u.date,
                title=u.title,
                line=parts_read(u.line),
                amount=u.amount,
                income=u.income,
                kind=u.kind,
                icon=u.icon,
                tint=u.tint,
            )
            for u in found.upcoming
        ],
        upcoming_total=found.upcoming_total,
        error=found.error,
        applied=[AppliedFilter(key=a.key, label=a.label, name=a.name) for a in found.applied],
    )


@router.get("/transaction-filters", response_model=FilterOptions)
def transaction_filters(accounts: Accounts, categories: Categories, transactions: Transactions):
    """The choices behind the Transactions screen's Filter sheet: accounts, categories (with their parent) and payees."""
    found = filter_options(accounts.list(), categories.list(include_closed=True), transactions)
    return FilterOptions(
        accounts=[FilterChoice(**a) for a in found["accounts"]],
        categories=[FilterChoice(**c) for c in found["categories"]],
        merchants=found["merchants"],
    )


@router.get("/transactions/{transaction_id}", response_model=TransactionDetails)
def transaction_view(
    transaction_id: UUID,
    accounts: Accounts,
    categories: Categories,
    transactions: Transactions,
    contacts: Contacts,
    categorise: Categorise,
    envelopes: Envelopes,
):
    """One entry as its details sheet shows it, with its two parts (2026-12-20): how its expense or income is split
    across categories, and how the money that crossed the budget's edge is split across envelopes."""
    found = transaction_details(transaction_id, transactions, contacts, _index(accounts, categories))
    if found is None:
        raise HTTPException(status_code=404, detail="transaction not found")
    t = found.row.transaction
    return TransactionDetails(
        row=row_read(found.row),
        from_label=found.from_label,
        to_label=found.to_label,
        from_lines=[
            LineRead(name=line.name, amount=line.amount, posted_on=line.posted_on) for line in found.from_lines
        ],
        to_lines=[LineRead(name=line.name, amount=line.amount, posted_on=line.posted_on) for line in found.to_lines],
        comment=t.comment,
        tags=list(t.tags or []),
        related_to=row_read(found.related_to) if found.related_to else None,
        related=[row_read(r) for r in found.related],
        person=PersonRef(id=found.person_id, name=found.person_name) if found.person_id and found.person_name else None,
        loan_like=found.loan_like,
        with_names=found.with_names,
        source=t.source,
        source_url=t.source_url,
        external_id=t.external_id,
        added_by=found.added_by,
        changed_by=found.changed_by,
        categories=categorise.split(transaction_id),
        envelopes=envelopes.split(transaction_id),
    )


@router.get("/home", response_model=HomeView)
def home(
    accounts: Accounts,
    categories: Categories,
    reports: Reports,
    transactions: Transactions,
    recurring: Recurring,
    budget: Budget,
    profiles: Profiles,
    coming: ComingUp,
    month: str = "",
):
    """Home for a month (`YYYY-MM`, never ahead): a greeting, the budget at a glance and a new person's first steps
    while some are left. The month's entries are the list's (`/views/transactions`), so every page of them refreshes together."""
    recurring.catch_up()  # record what has fallen due before Home is read
    found = home_view(parse_month(month, local_today()), accounts, categories, reports, transactions, budget, coming)
    g = found.glance
    return HomeView(
        greeting=greeting(local_now().hour, profiles.read().first_name),
        month=found.when.strftime("%Y-%m"),
        is_current=found.is_current,
        has_recorded=found.has_recorded,
        glance=GlanceRead(
            has_budget=g.has_budget,
            left=g.left,
            spent=g.spent,
            assigned=g.assigned,
            carried=g.carried,
            of=g.of,
            percent=g.percent,
            pace=g.pace,
        ),
        spent=found.summary.spent,
        steps=[StepRead(key=s.key, title=s.title, done=s.done, hint=s.hint) for s in found.steps]
        if found.steps_left
        else None,
        steps_done=sum(1 for s in found.steps if s.done),
        steps_total=len(found.steps),
        days_left=found.days_left,
        per_day=found.per_day,
        pace=PaceRead(**vars(found.pace))
        if found.pace
        else PaceRead(this_month=[], last_month=[], budget=None, last_month_name="", last_by_now=0, versus_last=0),
        soon=SoonRead(
            rows=[
                SoonRowRead(
                    date=r.date,
                    title=r.title,
                    amount=r.amount,
                    kind=r.kind,
                    icon=r.icon,
                    tint=r.tint,
                    line=parts_read(r.line),
                    bill=r.bill,
                    account_id=r.account_id,
                )
                for r in found.soon.rows
            ],
            going_out=found.soon.going_out,
            cash_after=found.soon.cash_after,
        )
        if found.soon
        else None,
        where=[ShareRead(**vars(s)) for s in found.where],
        watch=[WatchRead(**vars(w)) for w in found.watch],
        insight=InsightRead(**vars(found.insight)) if found.insight else None,
        worth=WorthRead(total=found.worth.total, change=found.worth.change) if found.worth else None,
    )


def _form_rows(rows: list[dict]) -> list[FormRow]:
    out = []
    for r in rows:
        posting, choice = r["posting"], r["account"]
        out.append(
            FormRow(
                choice=choice,
                amount=posting.amount if posting is not None else None,
                # A row on an account can carry the category of a payment into a loan or fund; a category row is it.
                category_id=posting.category_id if posting is not None and posting.category_id != choice else None,
                posted_on=getattr(posting, "posted_on", None) if posting is not None else None,
            )
        )
    return out


@router.get("/entry-form", response_model=EntryFormView)
def entry_form(
    accounts: Accounts,
    categories: Categories,
    transactions: Transactions,
    contacts: Contacts,
    transfers: Transfers,
    expenses: SharedExpenses,
    incomes: SharedIncomes,
    transaction_id: UUID | None = None,
    account: UUID | None = None,
    category: UUID | None = None,
    repeat: UUID | None = None,
    related: UUID | None = None,
    pay: UUID | None = None,
    amount: str = "",
    move: str = "",
    with_person: UUID | None = Query(default=None, alias="with"),
    mode: str = "",
    outside: bool = False,
):
    """Where the Add screen starts (`transaction_id` to edit; otherwise blank, or opened from an `account` or a
    `category`, as a `repeat`, `related` to an entry, to `pay` a card with `amount`, to `move` money `with` a person,
    inside the budget or `outside` it, or with `mode=split` to share a bill `with` a person), and what its pickers offer: the accounts by type with their
    balances and budget flags, the people, the categories, and where a new account or category can go."""
    try:
        if transaction_id is not None:
            start: EntryStart = edit_start(
                transaction_id, accounts, categories, transactions, contacts, transfers, expenses, incomes
            )
        else:
            start = new_start(
                accounts,
                categories,
                transactions,
                contacts,
                account,
                category,
                repeat,
                related,
                pay,
                amount,
                move,
                with_person,
                outside,
            )
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    edit = start if isinstance(start, EditStart) else None
    split = edit.mode == "split" if edit else mode == "split" and repeat is None
    tree = build_tree(accounts.list())
    people = [c for c in contacts.people() if c.archived_at is None] if contacts.has_people() else []
    transaction = edit.transaction if edit else None
    used = transaction.postings if transaction is not None else ()
    payee_person = edit.payee_person if edit else None
    return EntryFormView(
        editing=edit is not None,
        kind="expense"
        if split and edit is None
        else start.kind
        if start.kind in ("expense", "income", "transfer")
        else "other",
        date=transaction.date if transaction is not None else local_today(),
        total=start.total if start.total != "" else None,
        payee=start.payee,
        payee_person=PersonRef(id=payee_person.id, name=payee_person.name) if payee_person else None,
        comment=start.comment,
        tags=start.tags,
        related=row_read(start.related) if start.related else None,
        from_rows=_form_rows(start.from_rows),
        to_rows=_form_rows(start.to_rows),
        outside=start.outside,
        mode="split" if split else "simple",
        people=[PersonRef(id=c.id, name=c.name) for c in people],
        expense_share=expense_start(
            edit.bill if edit else None, with_person if split and edit is None and not move else None
        ),
        income_share=income_start(edit.shared_income if edit else None),
        person_page=edit.person_page if edit else None,
        groups=_pick_groups(
            (
                *posting_groups(tree, {p.account_id for p in used}, accounts.type_order()),
                *people_group(contacts, edit.keep_people if edit else set()),
                *category_groups(categories.list(include_closed=True), {p.category_id for p in used if p.category_id}),
            )
        ),
        account_types=_account_types(),
    )


def _pick_groups(groups: Iterable[tuple[str, list]]) -> list[PickGroupRead]:
    """The pickers' groups (accounts by type with balance and budget flag, People, Income and Expenses categories)."""
    return [
        PickGroupRead(
            title=title,
            options=[
                PickOptionRead(id=o.id, label=o.label, budget=o.budget, balance=o.balance, icon=o.icon, tint=o.tint)
                for o in options
            ],
        )
        for title, options in groups
    ]


def _account_types() -> list[AccountTypeOption]:
    """What a new account can be from the pickers' "＋ New": the account types, each with the root it sits under."""
    return [
        AccountTypeOption(key=cast(AccountType, key), name=TYPE_NAMES[key], icon=TYPE_ICONS[key], root=TYPE_ROOTS[key])
        for key in TYPE_KEYS
    ]


@router.post("/entry-share-preview", response_model=SharePreview)
def entry_share_preview(ask: SharePreviewAsk, contacts: Contacts, expenses: SharedExpenses, incomes: SharedIncomes):
    """What the Add screen's Split would do, as typed so far: each share and what is owed for a bill, your income and
    the people's parts for an income. Nothing is saved. A Split that cannot be saved yet is refused with the reason (400;
    404 for a person, account or category that is not the caller's), which the screen shows in place of the preview."""
    form = EntryForm(kind=ask.share.kind, payee=ask.payee, date=ask.date, total=ask.total, share=ask.share)
    people = {c.id for c in contacts.people()} if contacts.has_people() else set()
    try:
        if isinstance(ask.share, ExpenseShare):
            return SharePreview(kind="expense", expense=expenses.preview(expense_create(form, ask.share, people)))
        return SharePreview(kind="income", income=incomes.preview(income_create(form, ask.share, people)))
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=validation_message(e)) from None
    except ValueError as e:
        raise refused(e) from None


RELATED_LIMIT = 30


@router.get("/related-entries", response_model=list[RowRead])
def related_entries(
    accounts: Accounts, categories: Categories, transactions: Transactions, q: str = "", exclude: UUID | None = None
):
    """Earlier entries a new one can be related to: the newest 30 up to today, narrowed by `q` (payee, note or account),
    without `exclude` (the entry being edited) and the system's opening balances."""
    index = _index(accounts, categories)
    found = transactions.list(text=q, limit=RELATED_LIMIT + 1, date_to=local_today())
    return [row_read(to_row(t, index)) for t in found if t.id != exclude and t.payee not in SYSTEM_PAYEES][
        :RELATED_LIMIT
    ]


# ---- Accounts ---------------------------------------------------------------------------------------------------------


def _card(node: Node) -> AccountCard:
    account = node.account
    return AccountCard(
        id=account.id,
        name=account.name,
        balance=account.balance,
        owed=TYPE_ROOTS.get(account.type or "") == "Liabilities",
        closed=account.closed_on is not None,
        pinned=account.pinned,
        icon=type_icon(account),
        in_budget=account.type in BUDGET_KEYS,
    )


def register_read(row: RegisterRow) -> RegisterRowRead:
    return RegisterRowRead(**vars(row))


@router.get("/accounts", response_model=AccountsView)
def accounts_view(accounts: Accounts):
    """The Accounts page: its figure, net worth (every account at what was paid, people's included) with the sum behind
    it, then the pinned accounts and a row of cards per type in the person's order, each card with its balance.
    Closed accounts are listed too, marked, for "Load more"."""
    page = accounts_page(accounts, local_today())
    return AccountsView(
        net_worth=page.net_worth.total,
        net_worth_lines=[NetWorthLine(**vars(line)) for line in page.net_worth.lines],
        in_accounts=page.in_accounts,
        owed_on_cards=page.owed_on_cards,
        in_budget=page.in_budget,
        outside_budget=page.outside_budget,
        pinned=[_card(n) for n in page.pinned],
        kinds=[
            KindRow(
                name=k.name,
                type=cast(AccountType, k.type),
                icon=TYPE_ICONS[k.type],
                in_budget=k.type in BUDGET_KEYS,
                total=k.total,
                owed=k.owed,
                all_closed=k.all_closed,
                cards=[_card(n) for n in k.items],
            )
            for k in page.kinds
        ],
        has_closed=page.has_closed,
    )


@router.get("/accounts/{account_id}", response_model=AccountView)
def account_view(
    account_id: UUID, accounts: Accounts, offset: int = Query(default=0, ge=0), cycle: str = "", month: str = ""
):
    """An account's (or a group's) own page: its balance, a card's bill, a group's open accounts as cards, what is dated
    ahead, and its entries newest first with the running balance, a chunk at a time (`offset`: the `next_offset` of the
    chunk before). A card with its bill days shows one billing cycle: the one the day `cycle` (`YYYY-MM-DD`, usually a
    statement date) falls in, the current one for anything else. A Cash account shows one month
    (`month`, `YYYY-MM`; this month for anything else or later)."""
    try:
        when = date.fromisoformat(cycle) if cycle else None
    except ValueError:
        when = None
    try:
        today = local_today()
        page = account_page(accounts, account_id, today, offset, cycle=when, month=parse_month(month, today))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    node, account = page.node, page.node.account
    return AccountView(
        id=account.id,
        name=account.name,
        icon=type_icon(account),
        details=account.details,
        badge="system" if node.kind == "system" else "closed" if account.closed_on else None,
        sub=page.sub,
        closed_on=account.closed_on,
        balance=account.balance,
        balance_after=page.balance_after,
        direct=page.direct,
        bill=page.bill,
        cycle=page.cycle,
        month=page.month,
        bill_soon=page.bill is not None and page.bill.bill > 0 and 0 <= page.bill.days_to_due <= cards.DUE_SOON_DAYS,
        can_set_days=page.can_set_days,
        is_group=node.is_group,
        has_children=bool(node.children),
        cards=[_card(n) for n in page.cards],
        can_pin=page.can_pin,
        pinned=account.pinned,
        can_edit=node.kind == "user",
        postable=node.postable,
        new_transaction_url=page.new_transaction_url,
        upcoming=[
            UpcomingRead(
                id=u.transaction_id,
                date=u.date,
                title=u.title,
                line=parts_read(u.line),
                amount=u.amount,
                income=u.income,
                kind=u.kind,
                icon=u.icon,
                tint=u.tint,
            )
            for u in page.upcoming
        ],
        upcoming_total=page.upcoming_total,
        entries=[register_read(r) for r in page.entries],
        has_more=page.has_more,
        next_offset=page.next_offset,
    )


# ---- Categories -------------------------------------------------------------------------------------------------------


@router.get("/categories", response_model=CategoriesView)
def categories_view(categories: Categories, tab: str = "expense"):
    """The Categories page for a tab (`expense` or `income`): the open categories by name, each with its note and
    whether it is built in."""
    shown = tab if tab in TABS else "expense"
    return CategoriesView(
        tab="income" if shown == "income" else "expense",
        rows=[
            CategoryRowRead(
                id=c.id,
                name=c.name,
                icon=c.icon,
                tint=c.tint,
                details=c.details,
                built_in=c.system_key is not None,
            )
            for c in categories_page(categories, TABS[shown])
        ],
    )


def _category_budget(line: BudgetLine) -> CategoryBudgetRead:
    r = budget_view.reading(line)
    return CategoryBudgetRead(
        assigned=line.assigned,
        activity=line.activity,
        available=line.available,
        of=r.of,
        percent=r.percent,
        over=r.over,
    )


@router.get("/categories/{category_id}", response_model=CategoryView)
def category_view(category_id: UUID, categories: Categories, budget: Budget, month: str = ""):
    """A category's own page for a month: its figure, its entries newest first and, and the months it has
    figures in."""
    category = categories.read(category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="category not found")
    today = local_today()
    when = parse_month(month, today) if category.kind == "income" else budget_view.parse_month(month)
    last = when.replace(day=calendar.monthrange(when.year, when.month)[1])
    page = category_page(categories, budget, category, when, min(last, today))
    return CategoryView(
        id=category.id,
        name=category.name,
        icon=category.icon,
        tint=category.tint,
        details=category.details,
        kind=category.kind,
        built_in=category.system_key is not None,
        closed_on=category.closed_on,
        month=when.strftime("%Y-%m"),
        is_current=when == today.replace(day=1),
        total=page.total,
        can_delete=category.system_key is None and category.closed_on is None,
        new_transaction_url=page.new_transaction_url,
        entries=[register_read(r) for r in page.entries],
        budget=_category_budget(page.budget) if page.budget else None,
    )


# ---- the forms ----------------------------------------------------------------------------------------------------


@router.get("/account-form", response_model=AccountFormView)
def account_form_view(accounts: Accounts, account_id: UUID | None = None, type: str | None = None):
    """Where the account form starts: editing `account_id` (it keeps its type), or a new account, with `type` already
    chosen when the form was opened for one (`/accounts/new?type=…`; the Accounts page's + opens it with none). `types` are the four to pick from, in order."""
    try:
        form: AccountForm = (
            edit_account_form(accounts, account_id) if account_id is not None else new_account_form(accounts, type)
        )
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    account = form.node.account if form.node else None
    return AccountFormView(
        editing=account is not None,
        name=account.name if account else "",
        details=account.details if account else None,
        balance=account.balance if account else None,
        type=cast(AccountType | None, form.type),
        types=[
            AccountTypeChoice(key=cast(AccountType, key), name=name, icon=TYPE_ICONS[key]) for key, name in form.types
        ],
        statement_day=account.statement_day if account else None,
        due_day=account.due_day if account else None,
        bill_rounding=account.bill_rounding if account else "none",
    )


@router.get("/category-form", response_model=CategoryFormView)
def category_form_view(categories: Categories, category_id: UUID | None = None, root: str = "expense"):
    """Where the category form starts: editing `category_id`, or a new category (`root` = `expense` or `income`)."""
    try:
        form = category_form(categories, category_id, root)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    current = form.category
    return CategoryFormView(
        editing=current is not None,
        kind="income" if form.kind == "income" else "expense",
        name=current.name if current else "",
        details=current.details if current else None,
        icon=current.icon if current else None,
        icon_fixed=current is not None and current.system_key is not None,
        tint=current.tint if current else None,
        tints=list(TINTS),
    )


# ---- Categorise ----------------------------------------------------------------------------------------------------------


def _waiting_summary(found: WaitingSummary) -> WaitingSummaryRead:
    return WaitingSummaryRead(count=found.count, spent=found.spent, earned=found.earned)


@router.get("/to-categorise", response_model=ToCategoriseView)
def to_categorise_view(accounts: Accounts, categories: Categories, categorise: Categorise):
    """The Categorise sheet: the entries saved without a category, newest first (up to 50), each with the categories
    its payee went to before, and every open category, most used first."""
    found = categorise.waiting(_index(accounts, categories))
    return ToCategoriseView(
        summary=_waiting_summary(found.summary),
        entries=[
            WaitingEntryRead(row=row_read(w.row), kind=w.kind, amount=w.amount, suggested=w.suggested)
            for w in found.entries
        ],
        categories=[
            CategoryChipRead(id=c.id, name=c.name, kind=c.kind, icon=c.icon, tint=c.tint) for c in found.categories
        ],
    )


# ---- the to-do bell, Coming up, Recurring --------------------------------------------------------------------------


@router.get("/todo", response_model=TodoView)
def todo_view(todo: Todo):
    """The to-do bell's sheet: what needs a decision now (as `/todo/`, a card bill named by the card), and the spending
    categories a payment with no category can be given (`path` as "Food › Dining")."""
    found = todo.read()
    return TodoView(
        count=found.count,
        card_bills=[
            TodoBill(
                account_id=b.account_id,
                name=b.path.rsplit(":", 1)[-1],
                bill=b.bill,
                due_date=b.due_date,
                days_to_due=b.days_to_due,
            )
            for b in found.card_bills
        ],
        failing_rules=found.failing_rules,
    )


@router.get("/coming-up", response_model=ComingUpView)
def coming_up_view(service: ComingUp, accounts: Accounts, categories: Categories, through: date | None = None):
    """What is coming up after today, to the end of this month (or `through`), by day: each row's `title` and `line`
    (where the money comes from and goes, services/transaction_rows.row_line), `amount`, `income`, and the `recurring_id` of a rule or the
    `transaction_id` of an entry dated ahead; a day's `total` when every row goes one way and there is more than one."""
    try:
        found = coming_days(service, accounts, categories, through)
    except BudgetError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return ComingUpView(
        through=found.data.through,
        count=found.data.count,
        total=found.data.total,
        days=[
            ComingDayRead(
                date=d.date,
                total=d.total,
                rows=[
                    ComingRowRead(
                        title=r.title,
                        line=parts_read(r.line),
                        amount=r.item.amount,
                        income=r.item.income,
                        kind=r.kind,
                        recurring_id=r.item.recurring_id,
                        transaction_id=r.item.transaction_id,
                        icon=r.icon,
                        tint=r.tint,
                    )
                    for r in d.rows
                ],
            )
            for d in found.days
        ],
    )


def _rule_row(row: RuleRow) -> RuleRowRead:
    return RuleRowRead(
        id=row.rule.id,
        title=row.rule.payee or row.to_name,
        amount=row.amount,
        schedule=row.schedule,
        status=row.status,
        next_date=row.rule.next_date,
        last_error=row.rule.last_error,
    )


@router.get("/recurring", response_model=RecurringView)
def recurring_view(recurring: Recurring, accounts: Accounts, categories: Categories):
    """The Recurring list (what has fallen due is recorded first): the `live` rules (active, or `error` when the last
    one could not be recorded) and the `stopped` ones (`paused`, `ended`), each with its `title`, `amount` (a split:
    what leaves), `schedule` in words, `next_date` and `last_error`."""
    found = rule_rows(recurring, accounts, categories)
    return RecurringView(live=[_rule_row(r) for r in found.live], stopped=[_rule_row(r) for r in found.stopped])


@router.get("/recurring-form", response_model=RecurringFormView)
def recurring_form_view(
    accounts: Accounts, categories: Categories, recurring: Recurring, recurring_id: UUID | None = None
):
    """Where the recurring form starts: blank (an expense, every month, starting today) or a rule's (`recurring_id`)
    rows as the Add screen shows them, its schedule and, when editing, where it stands (`status`, `schedule`,
    `next_date`, `last_date`, `skipped_date`, `last_error`). The pickers offer what the Add screen's do, without
    People: a rule never records with a person."""
    rule = None
    if recurring_id is not None:
        rule = recurring.read(recurring_id)
        if rule is None:
            raise HTTPException(status_code=404, detail="recurring transaction not found")
    start = form_start(recurring, accounts, rule)
    tree = build_tree(accounts.list())
    used = {p.account_id for p in rule.postings if p.account_id} if rule else set()
    if rule is not None:
        used |= {a for a in (rule.from_account_id, rule.to_account_id) if a}
    used_categories = {c for c in ([rule.category_id] + [p.category_id for p in rule.postings]) if c} if rule else set()
    return RecurringFormView(
        editing=rule is not None,
        kind=start.kind if start.kind in ("expense", "income", "transfer") else "other",
        total=start.total if start.total != "" else None,
        payee=rule.payee or "" if rule else "",
        comment=rule.comment or "" if rule else "",
        tags=rule.tags if rule else [],
        from_rows=_form_rows(start.from_rows),
        to_rows=_form_rows(start.to_rows),
        groups=_pick_groups(
            (
                *posting_groups(tree, used, accounts.type_order()),
                *category_groups(categories.list(include_closed=True), used_categories),
            )
        ),
        account_types=_account_types(),
        frequency=rule.frequency if rule else "monthly",
        every=rule.every if rule else 1,
        start_date=rule.start_date if rule else local_today(),
        end_date=rule.end_date if rule else None,
        frequencies=[FrequencyChoice(value=v, name=n) for v, n in FREQUENCIES],
        status=rule_status(rule) if rule else None,
        schedule=describe(rule.frequency, rule.every) if rule else None,
        active=rule.active if rule else None,
        next_date=rule.next_date if rule else None,
        last_date=rule.last_date if rule else None,
        skipped_date=rule.skipped_date if rule else None,
        last_error=rule.last_error if rule else None,
    )


# ---- People ---------------------------------------------------------------------------------------------------------


@router.get("/people", response_model=PeopleView)
def people_view(contacts: Contacts, accounts: Accounts, proposals: Proposals, show: str = "all"):
    """The People list (`show`: `all`, `owed`: they owe you, `owe`: you owe them, `archived`): each person's `net` (above
    zero they owe you) and quiet line (`sub`), what is owed to you and by you in all, and whether anyone is archived."""
    style = grouping_for(accounts.currency().code)
    found = people_view_service.people_page(contacts, show, lambda value: money(value, style))
    return PeopleView(
        show=found.show,
        shows=[ShowChoice(key=k, name=n) for k, n in people_view_service.SHOWS.items()],
        has_archived=found.has_archived,
        everyone=found.everyone,
        owed_total=found.owed_total,
        owe_total=found.owe_total,
        difference=abs(found.owed_total - found.owe_total),
        label=found.label,
        rows=[PersonRowRead(id=r.person.id, name=r.person.name, sub=r.sub, net=r.person.net) for r in found.rows],
        waiting=len(proposals.incoming()),
    )


@router.get("/people/{contact_id}", response_model=PersonView)
def person_view(
    contact_id: UUID,
    contacts: Contacts,
    obligations: Obligations,
    summaries: ContactSummaries,
    links: Links,
    proposals: Proposals,
):
    """A person's page: what they owe you or you owe them, the `open` amounts (`who` says which way only when they are
    owed both ways; `settled` of `original` when part is paid) and the newest 30 entries done with them (`title`, `sub`,
    `income`), with how many older ones are not listed."""
    try:
        found = people_view_service.person_page(contact_id, contacts, obligations, summaries)
    except LookupError:
        raise HTTPException(status_code=404, detail="person not found") from None
    p = found.person
    link = links.status(contact_id)
    return PersonView(
        id=p.id,
        name=p.name,
        phone=p.phone,
        email=p.email,
        notes=p.notes,
        archived=p.archived,
        receivable=p.receivable,
        payable=p.payable,
        receivable_outside=p.receivable_outside,
        payable_outside=p.payable_outside,
        inside_net=p.receivable - p.payable,
        outside_net=p.receivable_outside - p.payable_outside,
        net=p.net,
        open=[
            OpenRowRead(
                transaction_id=r.obligation.source_transaction_id,
                name=r.name,
                date=r.obligation.date,
                who=r.who if found.both_ways else None,
                settled=r.obligation.settled_amount if r.partly else None,
                original=r.obligation.original_amount,
                outstanding=r.obligation.outstanding_amount,
                receivable=r.obligation.direction == "receivable",
                outside=r.obligation.outside,
            )
            for r in found.open
        ],
        activity=[
            ActivityRowRead(
                transaction_id=a.item.transaction_id,
                title=a.title,
                date=a.item.date,
                sub=a.detail,
                amount=a.item.amount,
                income=a.income,
                outside=a.item.outside,
            )
            for a in found.activity
        ],
        more_activity=found.more_activity,
        link=link,
        waiting=proposals.incoming(contact_id) if link.state == "linked" else [],  # only a link brings bills
    )


@router.get("/people/{contact_id}/entries/{transaction_id}", response_model=PersonEntryView)
def person_entry_view(
    contact_id: UUID, transaction_id: UUID, contacts: Contacts, summaries: ContactSummaries, proposals: Proposals
):
    """One entry done with a person, as its sheet shows it: `title`, the `notes` under it, whether it can be edited
    (an opening balance) or reversed (everything but an evened-out entry), and for a bill shared with them alone while
    linked, whether it can be sent to them on finode (`send`). 404 for an entry that is not theirs."""
    try:
        sheet = people_view_service.entry_sheet(contact_id, transaction_id, contacts, summaries)
    except LookupError:
        raise HTTPException(status_code=404, detail="entry not found") from None
    return PersonEntryView(
        transaction_id=sheet.item.transaction_id,
        title=sheet.title,
        date=sheet.item.date,
        amount=sheet.item.amount,
        notes=sheet.notes,
        can_edit=sheet.can_edit,
        can_reverse=sheet.can_reverse,
        send=proposals.send_state(contact_id, transaction_id) if sheet.item.purpose == "expense" else None,
    )


@router.get("/proposal-form", response_model=ProposalFormView)
def proposal_form_view(proposal_id: UUID, proposals: Proposals, accounts: Accounts, categories: Categories):
    """Where accepting a shared bill sent to you starts: the bill in your terms, your Expense categories, and your
    Cash and Credit accounts when you paid some of it (to say which). 404 for one that is not waiting for you."""
    try:
        proposal = proposals.read(proposal_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    spending = [g for g in category_groups(categories.list()) if g[0] == "Expenses"]
    paying = []
    if proposal.paid > 0:
        in_budget = {TYPE_NAMES[key] for key in MONEY_KEYS}
        tree = build_tree(accounts.list())
        paying = [g for g in posting_groups(tree, order=accounts.type_order()) if g[0] in in_budget]
    return ProposalFormView(proposal=proposal, categories=_pick_groups(spending), accounts=_pick_groups(paying))


@router.get("/people/{contact_id}/forgive", response_model=ForgiveFormView)
def forgive_form_view(contact_id: UUID, contacts: Contacts, categories: Categories, outside: bool = False):
    """Where the Forgive form starts: who owes whom (`direction`, null when nothing is owed), how much (`owed`, the
    amount it offers), today, and the categories of that side: Expense ones to let go of what they owe you, Income
    ones when they let you off what you owe. With `outside`, what is owed outside the budget, which takes no category.
    404 for a person who is not the caller's."""
    person = contacts.read(contact_id)
    if person is None:
        raise HTTPException(status_code=404, detail="person not found")
    receivable = person.receivable_outside if outside else person.receivable
    payable = person.payable_outside if outside else person.payable
    direction = "receivable" if receivable > 0 else "payable" if payable > 0 else None
    kind = "Income" if direction == "payable" else "Expenses"
    return ForgiveFormView(
        person_name=person.name,
        direction=direction,
        owed=receivable if direction == "receivable" else payable if direction else Decimal(0),
        date=local_today(),
        categories=[] if outside else _pick_groups(g for g in category_groups(categories.list()) if g[0] == kind),
        outside=outside,
    )


@router.get("/opening-form", response_model=OpeningFormView)
def opening_form_view(
    contact_id: UUID,
    contacts: Contacts,
    transfers: Transfers,
    obligations: Obligations,
    transaction_id: UUID | None = None,
):
    """Where the opening balance form starts: blank (they owe you, today) or the person's opening balance
    `transaction_id`, with what was already `paid` back. 404 for a person or entry that is not the caller's, or an entry
    that is not this person's opening balance."""
    person = contacts.read(contact_id)
    if person is None:
        raise HTTPException(status_code=404, detail="person not found")
    if transaction_id is None:
        return OpeningFormView(
            person_name=person.name,
            editing=False,
            direction="receivable",
            amount=None,
            date=local_today(),
            description="",
            paid=None,
        )
    try:
        found = transfers.read(transaction_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="entry not found") from None
    if found.purpose != "opening" or found.contact_id != contact_id:
        raise HTTPException(status_code=404, detail="entry not found")
    mine = next((o for o in obligations.list(contact_id) if o.id == found.obligation_id), None)
    if mine is None:
        raise HTTPException(status_code=404, detail="entry not found")
    return OpeningFormView(
        person_name=person.name,
        editing=True,
        direction=mine.direction,
        amount=found.amount,
        date=found.date,
        description=found.description or "",
        paid=mine.settled_amount if mine.settled_amount > 0 else None,
        outside=mine.outside,
    )


def _envelope_row(e: EnvelopeRead) -> EnvelopeRowRead:
    percent = None
    if e.last_fill:
        percent = 0 if e.balance <= 0 else min(100, int(round(e.balance / e.last_fill * 100, 0)))
    return EnvelopeRowRead(
        envelope_id=e.envelope_id,
        name=e.name,
        icon=e.icon,
        tint=e.tint,
        balance=e.balance,
        short=e.short,
        last_kind=e.last.kind if e.last else None,
        last_amount=e.last.amount if e.last else None,
        last_date=e.last.date if e.last else None,
        percent=percent,
    )


@router.get("/envelopes", response_model=EnvelopesView)
def envelopes_view(envelopes: Envelopes, categorise: Categorise):
    """The Envelopes page: Unallocated, the short envelopes (most short first) and the others, biggest first."""
    data = envelopes.view()
    rows = [_envelope_row(e) for e in data.envelopes]
    uncategorised = categorise.waiting_by_entry()
    return EnvelopesView(
        unallocated=data.unallocated,
        cash=data.cash,
        in_envelopes=data.in_envelopes,
        short_total=data.short_total,
        show_intro=data.started is None,
        has_budget_accounts=envelopes.has_budget_accounts(),
        short=[r for r in rows if r.short],
        rows=[r for r in rows if not r.short],
        to_categorise=_waiting_summary(categorise.summary_of(uncategorised)),
        to_file=data.to_file,
        to_file_total=data.to_file_total,
        to_sort=len(set(data.to_file_ids) | set(uncategorised)),
    )


def _to_sort_entry(
    row: TransactionRow, unfiled: dict[UUID, Decimal], uncategorised: dict[UUID, tuple[CategoryKindName, Decimal]]
) -> ToSortEntryRead:
    waits = uncategorised.get(row.transaction.id)
    return ToSortEntryRead(
        row=row_read(row),
        envelope_left=unfiled.get(row.transaction.id, ZERO),
        category_left=waits[1] if waits else ZERO,
        kind=waits[0] if waits else "none",
    )


@router.get("/to-sort", response_model=ToSortView)
def to_sort_view(
    accounts: Accounts, categories: Categories, transactions: Transactions, envelopes: Envelopes, categorise: Categorise
):
    """The entries to sort, newest first (up to 50): each with what is in no envelope and what has no category. Each
    opens its own page, where both parts are split."""
    unfiled = envelopes.waiting()
    uncategorised = categorise.waiting_by_entry()
    ids = list(set(unfiled) | set(uncategorised))
    loaded = transactions.read_many(ids)
    newest = sorted(loaded.values(), key=lambda t: (t.date, t.created), reverse=True)[:50]
    rows = list_rows(newest, _index(accounts, categories), transactions)
    return ToSortView(
        count=len(ids),
        envelope_total=sum(unfiled.values(), ZERO),
        uncategorised=len(uncategorised),
        entries=[_to_sort_entry(r, unfiled, uncategorised) for r in rows],
    )


@router.get("/to-file", response_model=ToFileView)
def to_file_view(accounts: Accounts, categories: Categories, transactions: Transactions, envelopes: Envelopes):
    """The entries whose money left the budget and is not all in envelopes yet, newest first (up to 50), each with what
    waits, and every open envelope with what is in it."""
    waiting = envelopes.waiting()
    loaded = transactions.read_many(list(waiting))
    newest = sorted(loaded.values(), key=lambda t: (t.date, t.created), reverse=True)[:50]
    rows = list_rows(newest, _index(accounts, categories), transactions)
    data = envelopes.view()
    return ToFileView(
        count=len(waiting),
        total=sum(waiting.values(), ZERO),
        entries=[ToFileEntryRead(row=row_read(r), left=waiting[r.transaction.id]) for r in rows],
        envelopes=[_envelope_row(e) for e in data.envelopes if not e.closed],
    )


@router.get("/envelope/{envelope_id}", response_model=EnvelopeView)
def envelope_view(envelope_id: UUID, envelopes: Envelopes):
    """One envelope's page: what is in it, this month's fills, spending and moves out, the register newest first, and
    the other envelopes for the Move sheet."""
    try:
        detail = envelopes.detail(envelope_id)
    except EnvelopeError as e:
        raise HTTPException(status_code=404 if "not found" in str(e) else 400, detail=str(e)) from None
    month = local_today().replace(day=1)
    this_month = [line for line in detail.lines if line.date >= month]
    others = [_envelope_row(e) for e in envelopes.view().envelopes if e.envelope_id != envelope_id and not e.closed]
    return EnvelopeView(
        envelope=_envelope_row(detail.envelope),
        filled_this_month=sum((ln.amount for ln in this_month if ln.kind in ("fill", "move_in")), ZERO),
        spent_this_month=-sum((ln.amount for ln in this_month if ln.kind in ("spend", "refund")), ZERO),
        moved_out_this_month=-sum((ln.amount for ln in this_month if ln.kind in ("move_out", "take_back")), ZERO),
        closed=detail.envelope.closed,
        lines=detail.lines,
        others=others,
    )
