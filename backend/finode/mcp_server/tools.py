"""The tools assistants call. Each one goes through the same services as the JSON API."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from functools import wraps
from typing import Annotated, Any, Literal, cast
from uuid import UUID

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field, ValidationError

from ..category_icons import GROUPS as ICON_GROUPS
from ..category_icons import check_icon
from ..clock import local_today
from ..config import settings
from ..models.api_token import TokenScope
from ..models.transaction import PostingSide
from ..models.utils import normalize_amount
from ..schemas import AccountCreate, AccountUpdate
from ..schemas.account import AccountType as AccountTypeKey
from ..schemas.account import RegisterEntry
from ..schemas.budget import BudgetRead
from ..schemas.category import CategoryCreate, CategoryRead, CategoryUpdate
from ..schemas.envelope import EnvelopeMoveCreate, EnvelopeRead
from ..schemas.recurring import RecurringCreate
from ..schemas.transaction import (
    MAX_BATCH,
    PostingCreate,
    PostingRead,
    TransactionCreate,
    TransactionPreview,
    TransactionRead,
    TransactionUpdate,
)
from ..services.account_types import TYPE_NAMES, TYPE_ROOTS
from ..services.validation import validation_message
from ..tags import clean_name, clean_names, tags_in
from ..version import VERSION
from .accounts import AccountIndex, Entry, Place, Places
from .categories import CategoryIndex
from .context import Services, services

INSTRUCTIONS = """\
finode is the user's personal double-entry ledger.

- Accounts sit under their type: Assets:Cash (bank accounts, cash, wallets such as a meal card or FASTag),
  Liabilities:Credit (credit cards), Assets:Reserve (money set aside outside the budget: funds, shares, deposits,
  EPF) and Liabilities:Loan (a home or car loan), plus Equity's Opening Balances; spending and income post to
  the single Expenses and Income accounts and are told apart by a budget category (Food, Rent, Salary: call
  list_categories; categories are one flat list). Refer to an account by its path (Assets:Cash:HDFC) or just its name
  when that is unique (HDFC); a category (Expenses:Food, or just Food) works wherever an account goes. Call
  list_accounts when unsure; never invent an account: ask the user, or create it with create_account if they agree.
  Every account the user adds is one of four kinds, shown as account_kind: Cash (a bank account, cash, a meal card,
  FASTag, a gift card), Credit (a credit card), Reserve or Loan; the kind must be given when one is created (never
  guess it: ask), and it never changes. The kinds themselves only hold the user's accounts and are never posted to.
  Cash and Credit are the budget; Reserve and Loan are outside it. Money moved between them carries a category
  on the Reserve or Loan line: going out of the budget a spending one (SIP, EMI), coming back an earning one
  (Redeemed, Borrowed); recorded without one, it waits on the user's Budgets page to be categorised. Moves wholly
  inside the budget need none, and moves wholly outside it take none: interest added to a Loan, or earned on a
  Reserve, goes to plain Expenses (or comes from plain Income) with no category, and the budget does not count it.
  An expense or income that also touches a Reserve or Loan (a salary paid partly into EPF, a bill paid partly from a
  deposit) carries one category, on the Expenses or Income line only: the budget counts just the part that entered
  or left Cash and Credit.
  A person the user deals with has accounts under Contacts: Assets:Contacts:Asha:Inside (what Asha owes the user) and
  Liabilities:Contacts:Asha:Inside (what the user owes Asha), part of the budget, and the same two named Outside for a
  large loan kept outside the budget. Only the app's People screens write to them: never post to them.
- get_net_worth gives net worth: every account at what was paid, Reserve, Loan and people included.
- Every account has an id (list_accounts, get_account). An id survives renames and moves, a path does not: keep
  ids when you remember an account, and give either to any tool that takes an account.
- Call get_status first when unsure what this connection may do, how much room is left today, or when the books
  last changed.
- Tags are labels on an entry, apart from its note: pass tags=["reimbursable", "goa-trip"] to record_transaction,
  record_split, record_transactions or update_transaction (update_transaction also takes add_tags and remove_tags).
  A # in a note is just text and is not read as a tag. list_tags shows the tags in use and search_transactions(tag=)
  finds the entries. Reuse an existing tag instead of inventing a near-duplicate. Renaming, merging and deleting tags
  need access to manage accounts.
- Categories say what money was for (Groceries, EMI, Salary), apart from the accounts. list_categories shows them
  with their paths; spending ones are what the budget plans against, earning ones label income. Spending sent
  to a category (to=Groceries) already carries it. When money goes into a Loan or a Reserve, pass category (EMI, SIP)
  to record_transaction, or on a row of record_split: that is what the budget counts; money coming back out of one
  into Cash or Credit takes an earning category (Redeemed, Borrowed). A row may name only a category
  instead of an account. create_category makes one and needs an icon: use the one the person names, else choose the
  closest from list_category_icons. Renaming, moving, closing and merging categories need access to manage accounts.
- get_card_bill gives a card's bill (what is due and when) from its statement day and due day.
- check_balance sets a statement's balance against the books and points at the entries that could explain a gap.
- payee_defaults tells how the user usually books a payee (which accounts); use it before guessing a category.
- Entries that come from outside finode (a bank SMS, a mail, a UPI app) should carry source (a short kind: gmail,
  upi...) and external_id (the reference that source gave it) when you record them. Recording the same pair again
  returns the entry already made (already_recorded) instead of a copy, so retrying is safe; search_transactions
  finds an entry by them. Search before recording something that may be there already.
- To record many entries at once (a statement, an EMI schedule), use record_transactions: up to 50, all saved or
  none, each with its own source and external_id so sending it again skips what is already there. Its dry_run
  shows the whole batch first.
- To show the user what a change would do before making it, pass dry_run=true to record_transaction, record_split,
  update_transaction or delete_transaction: every rule is checked and the answer says what would be saved, with
  nothing saved. It also works when the connection may only read.
- Money moves from one account to another. Spending is from an asset or liability (a bank, a
  card) to an expense; a salary is from Income to an asset. Use record_transaction for these, and
  record_split only when more than two accounts are involved.
- finode keeps everything in one currency, the user's own (shown by get_overview and list_accounts);
  there are no other currencies, shares or coins, and amounts are plain numbers in that currency.
- Amounts are always positive; the from/to accounts (or debit/credit sides) give the direction.
- Things that repeat (rent, salary, subscriptions) are recurring transactions: list_recurring shows
  them, create_recurring sets one up (finode then records each occurrence by itself, so do not also
  record the same payment by hand; give postings instead of from/to/amount for a split), stop_recurring
  pauses one and skip_recurring_occurrence leaves out just the next occurrence.
- A refund, reversal or cash-back can be linked to the earlier transaction with related_to (its id); it is a link
  only and changes no amount. resume_recurring restarts a paused recurring transaction. Deleting a transaction is for good
  (finode keeps no history), so confirm with the user first.
- Dates are YYYY-MM-DD; today's date is used when you leave the date out. Balances count entries
  up to today: an entry dated in the future shows once its day comes.
- The budget gives every unit of money a job (envelopes): get_budget shows what is ready to assign and each
  expense category's assigned, spent and available amounts; assign_to_category plans a month's money and
  move_budget_money shifts it between categories. These only change the plan, never the ledger, and the
  user chooses which accounts are part of the budget. Never assign more than is ready to assign unless asked.
- Envelopes are the classic way of the same budget (being introduced): each spending category is an envelope with a
  balance that carries forward. get_envelopes shows each one and Unallocated, get_envelope its register,
  fill_envelope puts money in from Unallocated and move_envelope_money moves it between envelopes or back.
- check_books confirms that debits equal credits in every transaction and overall; use it when the
  user doubts their numbers.
- Changes you make are marked in finode as made by this assistant. Confirm with the user before
  deleting anything, and read back what you recorded.
"""

READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)
IDEMPOTENT_WRITE = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)
DESTRUCTIVE = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False)

AccountType = Literal["Assets", "Liabilities", "Equity", "Income", "Expenses"]
Amount = Annotated[Decimal, Field(gt=0, description="A positive amount, e.g. 450 or 0.0125")]
TagsParam = Annotated[
    list[str] | None,
    Field(
        description="Labels on the entry, e.g. ['goa-trip', 'reimbursable']: at most 10, a # and capitals are ignored"
    ),
]
AccountRef = Annotated[str, Field(description="Account path such as Assets:Bank:HDFC, or a unique end of one (HDFC)")]
Source = Annotated[
    str | None,
    Field(max_length=40, description="Where it came from outside finode, a short kind such as gmail, upi or bank-sms"),
]
ExternalId = Annotated[
    str | None,
    Field(
        max_length=120,
        description="The reference that source gave it (a UPI reference, a card authorisation code, a message id). "
        "It needs a source. Recording the same source and reference again returns the entry already made "
        "instead of a copy",
    ),
]
SourceUrl = Annotated[str | None, Field(max_length=500, description="A web link back to the source")]
CategoryParam = Annotated[
    str | None,
    Field(
        description="What the money was for, a category such as EMI or Groceries (see list_categories). Say it for an "
        "expense or an income, and whenever money moves between Cash or Credit and a Reserve or a Loan: a spending "
        "one going in (EMI, SIP), an earning one coming out (Redeemed, Borrowed). Nothing is filled in for you: an "
        "expense or income left without one is Uncategorised, and a move across the budget's edge is refused"
    ),
]
DryRun = Annotated[
    bool,
    Field(
        description="Only check: run every rule and answer with what would be saved, without saving anything. "
        "Works on a read-only connection too, so it is the safe way to show the user a change before they allow it"
    ),
]
OptionalDate = Annotated[date | None, Field(description="YYYY-MM-DD; today when left out")]


def text(value: Decimal | None) -> str | None:
    """Amounts travel as strings so no precision is lost."""
    return None if value is None else format(normalize_amount(value), "f")


def _tool_errors(fn: Callable) -> Callable:
    """Turn the services' messages into tool errors the assistant can read and act on."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ToolError:
            raise
        except ValidationError as e:
            raise ToolError(validation_message(e)) from e
        except KeyError as e:
            raise ToolError(str(e.args[0]) if e.args else "not found") from e
        except (ValueError, LookupError) as e:
            raise ToolError(str(e)) from e

    return wrapper


def _transaction(t: TransactionRead, index: AccountIndex, s: Services) -> dict[str, Any]:
    if any(p.category_id and p.category_id not in index.category_names for p in t.postings):
        index = _index(s)  # a category this very write made (a person's first Uncategorised): only then read again
    total = sum((p.amount for p in t.postings if p.side == PostingSide.DEBIT), Decimal(0))
    return {
        "id": str(t.id),
        "date": t.date.isoformat(),
        "payee": t.payee,
        "note": t.comment,
        **({"tags": t.tags} if t.tags else {}),
        "total": text(total),
        "postings": [
            {
                **_line(p, index),
                **(
                    {"category": index.category_names.get(p.category_id), "category_id": str(p.category_id)}
                    if p.category_id
                    else {}
                ),
                **({"posted_on": p.posted_on.isoformat()} if p.posted_on else {}),
            }
            for p in t.postings
        ],
        "related_to": str(t.related_id) if t.related_id else None,
        "reference": {"source": t.source, "external_id": t.external_id, "url": t.source_url}
        if t.source or t.external_id or t.source_url
        else None,
        "created_via": _via(t.created_via),
        "updated_via": _via(t.updated_via),
    }


def _line(p: PostingRead | PostingCreate, index: AccountIndex) -> dict[str, Any]:
    """One line of an entry as an assistant sees it: where it went (by name and by id), which side, how much."""
    name, place_id = index.where(p.target, p.category_id)
    return {"account": name, "account_id": str(place_id), "side": p.side.value, "amount": text(p.amount)}


def _via(origin: str | None) -> str | None:
    if origin and origin.startswith("mcp:"):
        return f"assistant ({origin[4:]})"
    return origin


def _index(s: Services) -> AccountIndex:
    return AccountIndex(s.accounts.list(), s.categories.list(include_closed=True))


def _places(s: Services) -> Places:
    """The accounts and the categories together, for a tool that records. Built once per call: listing the accounts
    works out every balance, so a batch must not ask again for each entry."""
    categories = s.categories.list(include_closed=True)
    return Places(AccountIndex(s.accounts.list(), categories), CategoryIndex(categories))


def _sides(amount: Decimal, payer: Place, target: Place) -> list[PostingCreate]:
    """The two lines of money moving from one place to another; a category place posts to Expenses or Income."""
    if (payer.account, payer.category) == (target.account, target.category):
        raise ValueError("the from and to places must differ!")
    for bare, other in ((payer, target), (target, payer)):
        if bare.bare and not other.outside:
            raise ValueError(
                f"name a category instead of plain {bare.path} (list_categories): only money that stays outside the "
                "budget, such as interest added to a Loan or earned on a Reserve, can go without one!"
            )
    return [
        PostingCreate(account_id=target.account, side=PostingSide.DEBIT, amount=amount, category_id=target.category),
        PostingCreate(account_id=payer.account, side=PostingSide.CREDIT, amount=amount, category_id=payer.category),
    ]


def _categories(s: Services) -> CategoryIndex:
    return CategoryIndex(s.categories.list(include_closed=True))


def _category_id(places: Places, text: str | None) -> UUID | None:
    """The category a tool call names, or None when it names none: a spending one when the name fits both kinds, an
    earning one (Redeemed, Borrowed) only for money coming out of a Reserve or a Loan, which the entry's checks
    hold to."""
    if text is None or not text.strip():
        return None
    try:
        return places.categories.find(text, kind="spending", open_only=True).id
    except ValueError:
        return places.categories.find(text, open_only=True).id


def _label_simple(s: Services, places: Places, postings: list[PostingCreate], text: str | None) -> list[PostingCreate]:
    category = _category_id(places, text)
    if category is not None:
        s.accounts.label_simple(postings, category)
    return postings


def _related_id(value: str | None) -> UUID | None:
    return _transaction_id(value) if value and value.strip() else None


def _transaction_id(value: str) -> UUID:
    try:
        return UUID(value.strip())
    except ValueError:
        raise ToolError(f"'{value}' is not a transaction id: use the id from search_transactions!") from None


def _recurring_id(value: str) -> UUID:
    try:
        return UUID(value.strip())
    except ValueError:
        raise ToolError(f"'{value}' is not a recurring transaction id: use the id from list_recurring!") from None


# ---- reading ---------------------------------------------------------------------------------------


@_tool_errors
def get_overview() -> dict[str, Any]:
    """Cash on hand now (money in the bank, cash and prepaid wallet accounts less what is owed on the credit cards) and
    this month's money in and out so far, all in the user's currency."""
    with services() as s:
        summary = s.reports.summary()
        return {
            "currency": summary.currency,
            "cash_on_hand": text(summary.cash_on_hand),
            "this_month": {
                "from": summary.period_start.isoformat(),
                "to": summary.period_end.isoformat(),
                "income": text(summary.income),
                "expenses": text(summary.expenses),
                "spent": text(summary.spent),
                "net": text(summary.net_income),
            },
        }


@_tool_errors
def get_net_worth(
    as_of: Annotated[date | None, Field(description="The day (YYYY-MM-DD); today when left out")] = None,
) -> dict[str, Any]:
    """Net worth: everything the user owns less everything they owe, inside the budget or not, at what was paid (no
    market value), with the sum behind it: Cash, Reserve and what people owe the user, less Credit, Loan and what
    the user owes people."""
    with services() as s:
        found = s.reports.net_worth(as_of)
        return {
            "currency": found.currency,
            "as_of": found.as_of.isoformat(),
            "net_worth": text(found.net_worth),
            "assets": text(found.assets),
            "liabilities": text(found.liabilities),
            "lines": [{"name": line.name, "amount": text(line.amount), "taken_off": line.owed} for line in found.lines],
        }


@_tool_errors
def list_accounts(
    type: Annotated[AccountType | None, Field(description="Only accounts under this top-level account")] = None,
    include_closed: Annotated[
        bool, Field(description="Also list accounts the user has closed (they cannot be posted to)")
    ] = False,
) -> dict[str, Any]:
    """Every account with its id, path, type, balance and what it is for (details). Top-level accounts show the total of everything inside.
    An account the user added says which kind it is (account_kind: Cash, Credit, Reserve or Loan); Cash and Credit
    are part of the budget, Reserve and Loan are not. The kinds' own accounts (Assets:Cash…) hold them and are
    never posted to."""
    with services() as s:
        index = _index(s)
        place = {key: i for i, key in enumerate(s.accounts.type_order())}
        rows = sorted(index.sorted(), key=lambda e: place.get(e.account.type or "", -1) if e.account.type else -1)
        return {
            "currency": s.accounts.currency().code,
            "accounts": [
                _account_row(e, index)
                for e in rows
                if (type is None or e.root == type) and (include_closed or e.account.closed_on is None)
            ],
        }


def _account_row(e: Entry, index: AccountIndex) -> dict[str, Any]:
    """One account as list_accounts and the account tools show it."""
    return {
        "id": str(e.account.id),
        "path": e.path,
        "type": e.root,
        "balance": text(e.account.balance),
        "can_post": e.postable and e.account.closed_on is None,
        "details": None if e.is_root else e.account.details,
        **({"closed": e.account.closed_on.isoformat()} if e.account.closed_on else {}),
        **({"account_kind": TYPE_NAMES[e.account.type]} if e.account.type else {}),
        **({"pinned": True} if e.account.pinned else {}),
        **(
            {
                "statement_day": e.account.statement_day,
                "due_day": e.account.due_day,
                "bill_rounding": e.account.bill_rounding,
            }
            if e.account.statement_day is not None
            else {}
        ),
    }


@_tool_errors
def get_account(
    account: AccountRef,
    recent: Annotated[int, Field(ge=0, le=100, description="How many recent entries to include")] = 10,
) -> dict[str, Any]:
    """One account: its balance and its recent entries with a running balance."""
    with services() as s:
        index = _index(s)
        entry = index.find(account, allow_root=True)
        account_id = entry.account.id
        register = s.accounts.register(account_id) or []
        result: dict[str, Any] = {
            "id": str(account_id),
            "path": entry.path,
            "balance": text(entry.account.balance),
            "can_post": entry.postable,
            "sub_accounts": [e.path for e in index.sorted() if e.account.parent_id == account_id],
            "recent": [
                {
                    "transaction_id": str(r.transaction_id),
                    "date": r.date.isoformat(),
                    "payee": r.payee,
                    "note": r.comment,
                    "with": r.counter_accounts,
                    "change": text(r.change),
                    "balance": text(r.balance),
                }
                for r in reversed(register[-recent:] if recent else [])
            ],
        }
        return result


@_tool_errors
def search_transactions(
    date_from: Annotated[date | None, Field(description="On or after this day (YYYY-MM-DD)")] = None,
    date_to: Annotated[date | None, Field(description="On or before this day (YYYY-MM-DD)")] = None,
    account: Annotated[
        str | None, Field(description="Only transactions touching this account or its sub-accounts")
    ] = None,
    payee: Annotated[str | None, Field(description="Exactly this payee, capitals aside")] = None,
    text_contains: Annotated[str | None, Field(description="Case-insensitive text in the payee or note")] = None,
    kind: Annotated[
        Literal["expense", "income", "transfer"] | None, Field(description="Only spending, income or transfers")
    ] = None,
    min_amount: Annotated[Decimal | None, Field(ge=0, description="Smallest transaction total")] = None,
    max_amount: Annotated[Decimal | None, Field(ge=0, description="Largest transaction total")] = None,
    tag: Annotated[str | None, Field(description="Only entries with this tag (a # and capitals are ignored)")] = None,
    source: Annotated[str | None, Field(description="Only entries from this source (gmail, upi...)")] = None,
    external_id: Annotated[
        str | None, Field(description="Only the entry with this reference (use with source)")
    ] = None,
    limit: Annotated[int, Field(ge=1, le=200)] = 25,
    offset: Annotated[int, Field(ge=0, description="How many matches to skip, to read the next page")] = 0,
) -> dict[str, Any]:
    """Transactions, newest first. Besides the page asked for, the answer counts every match (`count`) and adds
    them up (`spent`, `earned`, `transferred`, and `account_net_change` when an account is given), so there is no
    need to page through everything to total it."""
    with services() as s:
        index = _index(s)
        entry = None
        category_id = None
        if account:
            try:
                entry = index.find(account, allow_root=True)
            except ValueError as no_account:
                try:  # a category filters the entries labelled with it
                    category_id = _categories(s).find(Places._category_text(account)[1]).id
                except ValueError:
                    raise no_account from None
        needle = (text_contains or "").casefold().strip()
        matches: list[tuple[TransactionRead, Decimal]] = []
        for t in s.transactions.list(
            account=entry.account.id if entry else None,
            also=category_id,
            date_from=date_from,
            date_to=date_to,
            kind=kind,
            payee=payee,
            source=source,
            external_id=external_id,
            tag=tag,
        ):
            total = sum((p.amount for p in t.postings if p.side == PostingSide.DEBIT), Decimal(0))
            if needle and needle not in f"{t.payee or ''} {t.comment or ''}".casefold():
                continue
            if min_amount is not None and total < min_amount:
                continue
            if max_amount is not None and total > max_amount:
                continue
            matches.append((t, total))
        sums = {"expense": Decimal(0), "income": Decimal(0), "transfer": Decimal(0)}
        for t, total in matches:
            sums[_kind(t, index)] += total
        page = matches[offset : offset + limit]
        result: dict[str, Any] = {
            "transactions": [_transaction(t, index, s) for t, _ in page],
            "count": len(matches),
            "offset": offset,
            "truncated": offset + limit < len(matches),
            "spent": text(sums["expense"]),
            "earned": text(sums["income"]),
            "transferred": text(sums["transfer"]),
        }
        if entry:
            result["account_net_change"] = text(_net_change(matches, entry, index))
        return result


def _kind(t: TransactionRead, index: AccountIndex) -> str:
    """Told apart as the Transactions page does: a debit to Expenses is spending, else a credit to Income is income."""
    roots = [(p.side, index.entries[p.account_id].root if p.account_id in index.entries else "") for p in t.postings]
    if any(side == PostingSide.DEBIT and root == "Expenses" for side, root in roots):
        return "expense"
    if any(side == PostingSide.CREDIT and root == "Income" for side, root in roots):
        return "income"
    return "transfer"


def _net_change(matches: list[tuple[TransactionRead, Decimal]], entry: Entry, index: AccountIndex) -> Decimal:
    """What the matches did to the account and everything inside it: up for its own kind of side, down for the other."""
    inside = {e.account.id for e in index.entries.values() if e.segments[: len(entry.segments)] == entry.segments}
    debit_normal = entry.root in ("Assets", "Expenses")
    change = Decimal(0)
    for t, _ in matches:
        for p in t.postings:
            if p.account_id in inside:
                up = (p.side == PostingSide.DEBIT) == debit_normal
                change += p.amount if up else -p.amount
    return change


@_tool_errors
def get_transaction(transaction_id: Annotated[str, Field(description="Id from search_transactions")]) -> dict[str, Any]:
    """One transaction with all its postings."""
    with services() as s:
        t = s.transactions.read(_transaction_id(transaction_id))
        if t is None:
            raise ToolError("transaction not found")
        index = _index(s)
        found = _transaction(t, index, s)
        found["related"] = [
            {"id": str(r.id), "date": r.date.isoformat(), "payee": r.payee} for r in s.transactions.related(t.id)
        ]
        return found


@_tool_errors
def check_balance(
    account: AccountRef,
    statement_balance: Annotated[
        Decimal, Field(description="The balance the bank or card statement shows (for a card or loan: what is owed)")
    ],
    as_of: Annotated[date | None, Field(description="The statement's day (YYYY-MM-DD); today when left out")] = None,
    days: Annotated[int, Field(ge=0, le=90, description="How many days back to list entries")] = 14,
) -> dict[str, Any]:
    """Set a bank or card statement's balance against finode's books on the same day. Says whether they agree, by
    how much they differ, and lists the recent entries, marking those exactly as large as the difference (the
    likely missing or extra one). Nothing is changed."""
    with services() as s:
        index = _index(s)
        entry = index.find(account, allow_root=True)
        check = s.accounts.check_balance(entry.account.id, statement_balance, as_of, days)
        if check is None:
            raise ToolError("account not found")

        def row(e: RegisterEntry) -> dict[str, Any]:
            return {
                "transaction_id": str(e.transaction_id),
                "date": e.date.isoformat(),
                "payee": e.payee,
                "with": e.counter_accounts,
                "change": text(e.change),
            }

        return {
            "account": check.path,
            "account_id": str(check.account_id),
            "as_of": check.as_of.isoformat(),
            "matches": check.matches,
            "book_balance": text(check.book_balance),
            "statement_balance": text(check.statement_balance),
            "difference": text(check.difference),
            "recent": [row(e) for e in check.recent],
            "same_size_as_difference": [row(e) for e in check.same_size_as_difference],
        }


@_tool_errors
def get_card_bill(account: AccountRef) -> dict[str, Any]:
    """A card's (or loan's) bill: what was owed when its latest statement closed, less the payments and refunds since,
    when it is due, and what has been spent since. Worked out from the account's statement day and due day (set them
    with update_account or create_account); nothing is stored. To pay it, record a transfer from a bank account."""
    with services() as s:
        entry = _index(s).find(account)
        bill = s.accounts.bill(entry.account.id)
        if bill is None:
            raise ToolError("account not found")
        return {
            "account": entry.path,
            "account_id": str(bill.account_id),
            "statement_date": bill.statement_date.isoformat(),
            "due_date": bill.due_date.isoformat(),
            "days_to_due": bill.days_to_due,
            "next_statement_date": bill.next_statement_date.isoformat(),
            "statement_balance": text(bill.statement_balance),
            "paid_since": text(bill.paid_since),
            "spent_since": text(bill.spent_since),
            "statement_due": text(bill.statement_due),
            "rounded_by": text(bill.rounded_by),
            "bill": text(bill.bill),
            "owed_total": text(bill.owed_total),
        }


@_tool_errors
def list_tags() -> dict[str, Any]:
    """The tags the user has put on entries (reimbursable, goa-trip), most used first, with how many entries carry each.
    To tag an entry pass `tags` (or add_tags) when recording or updating it; find the entries with
    search_transactions(tag=)."""
    with services() as s:
        return {
            "tags": [
                {"tag": t.tag, "uses": t.uses, "last_used": t.last_used.isoformat()} for t in s.transactions.tags()
            ]
        }


@_tool_errors
def payee_defaults(
    payee: Annotated[str, Field(description="A payee or part of one; empty for the most used")] = "",
    limit: Annotated[int, Field(ge=1, le=20)] = 5,
) -> dict[str, Any]:
    """How the user usually books a payee: the accounts of their newest entry with that payee (from -> to), the kind
    (expense, income or transfer), how many times, and other routes seen. Use it to pick accounts the way the user
    does instead of guessing."""
    with services() as s:
        return {
            "payees": [
                {
                    "payee": d.payee,
                    "exact": d.exact,
                    "uses": d.uses,
                    "kind": d.kind,
                    "usually": {
                        "from": d.from_account.path,
                        "from_id": str(d.from_account.id),
                        "to": d.to_account.path,
                        "to_id": str(d.to_account.id),
                    },
                    "other_routes": [
                        {"from": o.from_account.path, "to": o.to_account.path, "uses": o.uses} for o in d.other_routes
                    ],
                }
                for d in s.transactions.payee_defaults(payee, limit)
            ]
        }


@_tool_errors
def spending_breakdown(
    kind: Annotated[Literal["expenses", "income"], Field(description="Expenses or income")] = "expenses",
    date_from: Annotated[date | None, Field(description="First day; the 1st of this month when left out")] = None,
    date_to: Annotated[date | None, Field(description="Last day; today when left out")] = None,
) -> dict[str, Any]:
    """Expenses (or income) for a period per category, largest first: what the money was for, as the budget counts
    it, so paying into a loan is spending in its category."""
    with services() as s:
        report = s.reports.breakdown("Expenses" if kind == "expenses" else "Income", date_from, date_to)
        return {
            "kind": kind,
            "currency": report.currency,
            "from": report.period_start.isoformat(),
            "to": report.period_end.isoformat(),
            "total": text(report.total),
            "by_category": [
                {"category": line.account.replace(" › ", ":"), "amount": text(line.amount)} for line in report.lines
            ],
        }


@_tool_errors
def list_recurring() -> dict[str, Any]:
    """The user's recurring transactions (rent, salary, subscriptions): who pays whom, how often, and
    when the next one is due."""
    with services() as s:
        index = _index(s)
        rules = s.recurring.list()
        return {
            "recurring": [
                {
                    "id": str(r.id),
                    **(
                        {
                            "postings": [
                                {
                                    "account": index.where(p.target, p.category_id)[0],
                                    "side": p.side.value,
                                    "amount": text(p.amount),
                                }
                                for p in r.postings
                            ],
                        }
                        if r.postings
                        else {
                            "from": index.where(cast(UUID, r.from_account_id), r.category_id)[0],
                            "to": index.where(cast(UUID, r.to_account_id), r.category_id)[0],
                            "amount": text(r.amount),
                        }
                    ),
                    "payee": r.payee,
                    "note": r.comment,
                    **({"tags": r.tags} if r.tags else {}),
                    "every": f"{r.every} {r.frequency}" if r.every != 1 else r.frequency,
                    "start_date": r.start_date.isoformat(),
                    "end_date": r.end_date.isoformat() if r.end_date else None,
                    "next_due": r.next_date.isoformat() if r.active else None,
                    "status": "active" if r.active else "paused or ended",
                    **({"problem": r.last_error} if r.last_error else {}),
                }
                for r in rules
            ]
        }


# ---- writing ---------------------------------------------------------------------------------------


@_tool_errors
def record_transaction(
    amount: Annotated[Amount, Field(description="How much leaves the 'from' account")],
    from_account: Annotated[
        str, Field(description="Where the money comes from, e.g. Assets:Bank:HDFC or Liabilities:Card")
    ],
    to_account: Annotated[str, Field(description="Where it goes, e.g. Expenses:Food")],
    date: OptionalDate = None,
    payee: Annotated[str | None, Field(max_length=40)] = None,
    note: Annotated[str | None, Field(max_length=200)] = None,
    category: CategoryParam = None,
    related_to: Annotated[
        str | None,
        Field(
            description="Id of an earlier transaction this one is related to (a refund, a reversal); see search_transactions"
        ),
    ] = None,
    tags: TagsParam = None,
    source: Source = None,
    external_id: ExternalId = None,
    source_url: SourceUrl = None,
    dry_run: DryRun = False,
) -> dict[str, Any]:
    """Record money moving from one account to another: spending, income or a transfer. When the entry comes from
    something outside finode (a bank message, a mail), pass its source and external_id: sending the same pair
    again is safe, it answers with the entry already recorded (`already_recorded`) and makes no copy."""
    with services() as s:
        places = _places(s)
        index = places.accounts
        postings = _label_simple(
            s, places, _sides(amount, places.find(from_account), places.find(to_account)), category
        )
        data = TransactionCreate(
            date=date or _today(),
            payee=(payee or "").strip() or None,
            comment=(note or "").strip() or None,
            postings=postings,
            related_id=_related_id(related_to),
            tags=tags or [],
            source=source,
            external_id=external_id,
            source_url=source_url,
        )
        if dry_run:
            return _noticed(_dry_run("would_record", s.transactions.preview_create(data), index), note)
        saved, made = s.transactions.create_once(data)
        return _noticed(_recorded(saved, made, index, s), note)


def _noticed(result: dict[str, Any], note: str | None) -> dict[str, Any]:
    """Tags used to be #words in a note: say so when an assistant still writes them there, instead of guessing."""
    if tags_in(note):
        result["notice"] = (
            "Tags are not read from the note: the #words stay text. Pass them in `tags` "
            "(add_tags / remove_tags on update_transaction)."
        )
    return result


def _recorded(saved: TransactionRead, made: bool, index: AccountIndex, s: Services) -> dict[str, Any]:
    result: dict[str, Any] = {"recorded": _transaction(saved, index, s)}
    if not made:
        result["already_recorded"] = True
    return result


def _dry_run(key: str, preview: TransactionPreview, index: AccountIndex) -> dict[str, Any]:
    """What a dry run answers: the entry as it would be (or is) saved, marked as not saved."""
    debits = sum((p.amount for p in preview.postings if p.side == PostingSide.DEBIT), Decimal(0))
    entry: dict[str, Any] = {
        "id": str(preview.id) if preview.id else None,
        "date": preview.date.isoformat(),
        "payee": preview.payee,
        "note": preview.comment,
        "total": text(debits),
        "postings": [_line(p, index) for p in preview.postings],
        "related_to": str(preview.related_id) if preview.related_id else None,
        "reference": {"source": preview.source, "external_id": preview.external_id, "url": preview.source_url}
        if preview.source or preview.external_id or preview.source_url
        else None,
    }
    result: dict[str, Any] = {"dry_run": True, "saved": False, key: entry}
    if preview.already_recorded:
        result["already_recorded"] = str(preview.already_recorded)
    return result


class PostingIn(BaseModel):
    account: AccountRef | None = Field(
        default=None, description="The account; leave it out and name only the category (an expense or income one)"
    )
    category: str | None = Field(
        default=None,
        description="What the row was for (see list_categories). Needed when there is no account; otherwise only on "
        "a Reserve or Loan row when another row is Cash or Credit (SIP, EMI going in; Redeemed, Borrowed out)",
    )
    side: Literal["debit", "credit"] = Field(
        description="debit: money into an asset or expense (or paying down a liability); credit: the other way"
    )
    amount: Amount
    posted_on: date | None = Field(
        default=None,
        description="Cards: the day the account posts this row when it is not the entry's date (YYYY-MM-DD, never "
        "before it). A card's bill counts the row by this day",
    )


def _postings(rows: list[PostingIn], places: Places) -> list[PostingCreate]:
    found = []
    for row in rows:
        if not row.account and not row.category:
            raise ValueError("each row needs an account or a category!")
        category = _category_id(places, row.category)
        place = places.find(row.account) if row.account else None
        found.append(
            PostingCreate(
                account_id=place.account if place else None,
                side=PostingSide(row.side),
                amount=row.amount,
                category_id=category or (place.category if place else None),
                posted_on=row.posted_on,
            )
        )
    return found


@_tool_errors
def record_split(
    postings: Annotated[list[PostingIn], Field(min_length=2, description="Debits and credits; they must balance")],
    date: OptionalDate = None,
    payee: Annotated[str | None, Field(max_length=40)] = None,
    note: Annotated[str | None, Field(max_length=200)] = None,
    related_to: Annotated[
        str | None,
        Field(
            description="Id of an earlier transaction this one is related to (a refund, a reversal); see search_transactions"
        ),
    ] = None,
    tags: TagsParam = None,
    source: Source = None,
    external_id: ExternalId = None,
    source_url: SourceUrl = None,
    dry_run: DryRun = False,
) -> dict[str, Any]:
    """Record a transaction with several rows, e.g. a bill split across categories or a salary
    with deductions. Debits must equal credits. source and external_id work as for record_transaction."""
    with services() as s:
        places = _places(s)
        index = places.accounts
        data = TransactionCreate(
            date=date or _today(),
            payee=(payee or "").strip() or None,
            comment=(note or "").strip() or None,
            postings=_postings(postings, places),
            related_id=_related_id(related_to),
            tags=tags or [],
            source=source,
            external_id=external_id,
            source_url=source_url,
        )
        if dry_run:
            return _noticed(_dry_run("would_record", s.transactions.preview_create(data), index), note)
        saved, made = s.transactions.create_once(data)
        return _noticed(_recorded(saved, made, index, s), note)


class BatchItem(BaseModel):
    """One entry of record_transactions: either amount, from_account and to_account, or postings."""

    amount: Amount | None = None
    from_account: AccountRef | None = None
    to_account: AccountRef | None = None
    postings: list[PostingIn] | None = Field(default=None, description="For a split, instead of amount/from/to")
    date: OptionalDate = None
    payee: Annotated[str | None, Field(max_length=40)] = None
    note: Annotated[str | None, Field(max_length=200)] = None
    related_to: str | None = Field(default=None, description="Id of an earlier transaction this one is related to")
    category: CategoryParam = None
    tags: TagsParam = None
    source: Source = None
    external_id: ExternalId = None
    source_url: SourceUrl = None


@_tool_errors
def record_transactions(
    entries: Annotated[
        list[BatchItem],
        Field(min_length=1, max_length=MAX_BATCH, description="Up to 50 entries; each is a simple one or a split"),
    ],
    dry_run: DryRun = False,
) -> dict[str, Any]:
    """Record several transactions as one: all are saved or none (one approval, one check). Give each entry a
    source and external_id so the batch can be sent again safely: entries already recorded are skipped
    (`already_recorded`). Any problem refuses the whole batch and names the entries at fault by their number
    (1 is the first)."""
    with services() as s:
        places = _places(s)
        index = places.accounts
        data: list[TransactionCreate] = []
        problems: list[str] = []
        for number, e in enumerate(entries, start=1):
            try:
                data.append(_batch_entry(e, s, places))
            except (ValueError, LookupError, ValidationError) as err:
                message = validation_message(err) if isinstance(err, ValidationError) else str(err)
                problems.append(f"entry {number}: {message}")
        if problems:
            raise ToolError("nothing was saved. " + " ".join(problems))
        result = s.transactions.record_batch(data, dry_run)
        out: list[dict[str, Any]] = []
        for r in result.entries:
            if isinstance(r.transaction, TransactionPreview):
                shown = _dry_run("entry", r.transaction, index)["entry"]
            else:
                shown = _transaction(r.transaction, index, s)
            out.append({"entry": r.item, "status": r.status, "transaction": shown})
        return {
            "dry_run": result.dry_run,
            "saved": result.saved,
            "recorded": result.created,
            "already_recorded": result.already_recorded,
            "entries": out,
        }


def _batch_entry(e: BatchItem, s: Services, places: Places) -> TransactionCreate:
    simple = (e.amount, e.from_account, e.to_account)
    if e.postings is not None:
        if any(v is not None for v in simple):
            raise ValueError("give either amount, from_account and to_account, or postings, not both!")
        postings = _postings(e.postings, places)
    else:
        if any(v is None for v in simple):
            raise ValueError("give amount, from_account and to_account, or postings!")
        postings = _label_simple(
            s,
            places,
            _sides(
                cast(Decimal, e.amount), places.find(cast(str, e.from_account)), places.find(cast(str, e.to_account))
            ),
            e.category,
        )
    return TransactionCreate(
        date=e.date or _today(),
        payee=(e.payee or "").strip() or None,
        comment=(e.note or "").strip() or None,
        postings=postings,
        related_id=_related_id(e.related_to),
        tags=e.tags or [],
        source=e.source,
        external_id=e.external_id,
        source_url=e.source_url,
    )


@_tool_errors
def update_transaction(
    transaction_id: Annotated[str, Field(description="Id from search_transactions")],
    date: Annotated[date | None, Field(description="New date (YYYY-MM-DD)")] = None,
    payee: Annotated[str | None, Field(max_length=40, description="New payee; an empty string clears it")] = None,
    note: Annotated[str | None, Field(max_length=200, description="New note; an empty string clears it")] = None,
    postings: Annotated[
        list[PostingIn] | None, Field(description="All the rows again, replacing the old ones; leave out to keep them")
    ] = None,
    related_to: Annotated[
        str | None,
        Field(description="Id of an earlier transaction this one is related to; an empty string removes the link"),
    ] = None,
    tags: Annotated[
        list[str] | None,
        Field(
            description="All the entry's tags again, replacing the old ones; [] takes them all off; leave out to keep"
        ),
    ] = None,
    add_tags: Annotated[list[str] | None, Field(description="Tags to put on, keeping the ones it has")] = None,
    remove_tags: Annotated[list[str] | None, Field(description="Tags to take off, keeping the others")] = None,
    source: Annotated[Source, Field(description="New source; an empty string clears it")] = None,
    external_id: Annotated[
        ExternalId, Field(description="New reference (needs a source); an empty string clears it")
    ] = None,
    source_url: Annotated[SourceUrl, Field(description="New link; an empty string clears it")] = None,
    dry_run: DryRun = False,
) -> dict[str, Any]:
    """Change a transaction. Only what you pass changes."""
    transaction_uuid = _transaction_id(transaction_id)
    with services() as s:
        index = _index(s)
        existing = s.transactions.read(transaction_uuid)
        if existing is None:
            raise ToolError("transaction not found")
        changes: dict[str, Any] = {}
        if date is not None:
            changes["date"] = date
        if payee is not None:
            changes["payee"] = payee.strip() or None
        if note is not None:
            changes["comment"] = note.strip() or None
        if postings is not None:
            changes["postings"] = _postings(postings, _places(s))
        if related_to is not None:
            changes["related_id"] = _related_id(related_to)
        if tags is not None or add_tags or remove_tags:
            if tags is not None and (add_tags or remove_tags):
                raise ToolError("give either tags (all of them) or add_tags / remove_tags, not both!")
            if tags is not None:
                changes["tags"] = tags
            else:
                gone = set(clean_names(remove_tags))
                changes["tags"] = [t for t in [*existing.tags, *clean_names(add_tags)] if t not in gone]
        for key, value in (("source", source), ("external_id", external_id), ("source_url", source_url)):
            if value is not None:
                changes[key] = value
        if not changes:
            raise ToolError(
                "nothing to change: pass a date, payee, note, postings, related_to, tags, source, external_id or source_url!"
            )
        if dry_run:
            return _noticed(
                _dry_run(
                    "would_become", s.transactions.preview_update(transaction_uuid, TransactionUpdate(**changes)), index
                ),
                note,
            )
        saved = s.transactions.update(transaction_uuid, TransactionUpdate(**changes))
        if saved is None:
            raise ToolError("transaction not found")
        return _noticed({"updated": _transaction(saved, index, s)}, note)


@_tool_errors
def delete_transaction(
    transaction_id: Annotated[str, Field(description="Id from search_transactions")],
    dry_run: DryRun = False,
) -> dict[str, Any]:
    """Delete a transaction for good. Ask the user to confirm first."""
    transaction_uuid = _transaction_id(transaction_id)
    with services() as s:
        index = _index(s)
        if dry_run:
            return _dry_run("would_delete", s.transactions.preview_delete(transaction_uuid), index)
        existing = s.transactions.read(transaction_uuid)
        if existing is None:
            raise ToolError("transaction not found")
        s.transactions.delete(transaction_uuid)
        return {"deleted": _transaction(existing, index, s)}


@_tool_errors
def create_account(
    name: Annotated[str, Field(max_length=40, description="The new account's own name, without ':'")],
    kind: Annotated[
        Literal["Cash", "Credit", "Reserve", "Loan", "Investment"],
        Field(
            description="Cash for a bank account, cash or a prepaid wallet; Credit for a credit card (both part of the "
            "budget); Reserve for money set aside outside the budget (a fund, shares, a deposit, EPF; Investment, its "
            "name until December 2026, means the same); Loan for money owed on a loan (both outside the budget). It "
            "cannot be changed later"
        ),
    ],
    opening_balance: Annotated[
        Decimal | None, Field(ge=0, description="What it holds today (a credit card: what is owed on it)")
    ] = None,
    details: Annotated[str | None, Field(max_length=200, description="What the account is for, in a few words")] = None,
    statement_day: Annotated[
        int | None,
        Field(ge=1, le=31, description="Credit cards: the day of the month the bill closes (31 = last day)"),
    ] = None,
    due_day: Annotated[
        int | None, Field(ge=1, le=31, description="Credit cards: the day of the month the bill must be paid by")
    ] = None,
    bill_rounding: Annotated[
        Literal["none", "nearest", "up"] | None,
        Field(description="Credit cards: how the bank rounds the bill (to the paisa, nearest rupee, or up)"),
    ] = None,
) -> dict[str, Any]:
    """Add an account of the kind Cash (a bank account, cash, a wallet), Credit (a credit card), Reserve or Loan.
    Cash and Credit are part of the budget; Reserve and Loan are outside it.
    Check list_accounts first so you don't create a duplicate."""
    with services() as s:
        index = _index(s)
        wanted = "Reserve" if kind == "Investment" else kind  # its name until 2026-12-05
        key = next(k for k, n in TYPE_NAMES.items() if n == wanted)
        root = next(e for e in index.entries.values() if e.is_root and e.account.name == TYPE_ROOTS[key])
        parent = next(e for e in index.entries.values() if e.account.system_key == key)
        name = name.strip()
        # Names are unique under a root, whichever type holds them.
        twin = next(
            (
                e
                for e in index.entries.values()
                if e.path.startswith(f"{root.path}:")
                and e.account.system_key is None
                and e.account.name.casefold() == name.casefold()
            ),
            None,
        )
        if twin:
            raise ToolError(f"'{root.path}' already has an account named '{twin.account.name}': use {twin.path}!")
        created = s.accounts.create(
            AccountCreate(
                name=name,
                details=(details or "").strip() or None,
                type=cast(AccountTypeKey, key),
                balance=opening_balance or Decimal("0.00"),
                statement_day=statement_day,
                due_day=due_day,
                bill_rounding=bill_rounding or "none",
            )
        )
        return {
            "created": {
                "id": str(created.id),
                "path": f"{parent.path}:{created.name}",
                "balance": text(created.balance),
            }
        }


@_tool_errors
def update_account(
    account: AccountRef,
    name: Annotated[str | None, Field(max_length=40, description="New name, without ':'")] = None,
    details: Annotated[
        str | None, Field(max_length=200, description="New 'use this for…' note; empty clears it")
    ] = None,
    pinned: Annotated[
        bool | None,
        Field(description="Pin an open asset or liability account to the top of the Accounts page, or unpin it"),
    ] = None,
    statement_day: Annotated[
        int | None,
        Field(ge=1, le=31, description="Credit cards: the day of the month the bill closes (31 = last day)"),
    ] = None,
    due_day: Annotated[
        int | None, Field(ge=1, le=31, description="Credit cards: the day of the month the bill must be paid by")
    ] = None,
    bill_rounding: Annotated[
        Literal["none", "nearest", "up"] | None,
        Field(description="Credit cards: how the bank rounds the bill (to the paisa, nearest rupee, or up)"),
    ] = None,
) -> dict[str, Any]:
    """Rename an account, change its note, pin it, or change a credit card's bill settings. It keeps its kind, its history
    and its id. The types themselves (Cash, Credit, Reserve, Loan), the top-level accounts and Opening Balances cannot be changed. Tell the user
    what you are changing first."""
    with services() as s:
        index = _index(s)
        entry = index.find(account)
        changes: dict[str, Any] = {}
        if name is not None:
            changes["name"] = name
        if details is not None:
            changes["details"] = details.strip() or None
        if pinned is not None:
            changes["pinned"] = pinned
        if statement_day is not None or due_day is not None:
            changes["statement_day"] = statement_day if statement_day is not None else entry.account.statement_day
            changes["due_day"] = due_day if due_day is not None else entry.account.due_day
        if bill_rounding is not None:
            changes["bill_rounding"] = bill_rounding
        if not changes:
            raise ToolError("nothing to change: pass a name, details, pinned, a bill day or bill_rounding!")
        before = entry.path
        s.accounts.update(entry.account.id, AccountUpdate(**changes))
        fresh = _index(s)
        return {"updated": _account_row(fresh.entries[entry.account.id], fresh), "was": before}


@_tool_errors
def close_account(account: AccountRef) -> dict[str, Any]:
    """Close an account and everything inside it: nothing more can be posted to it and it leaves the pickers, but
    its history stays and the user can reopen it. Refused while anything inside still holds money or a recurring
    transaction still uses it. (A category is closed with close_category.)"""
    with services() as s:
        entry = _index(s).find(account)
        s.accounts.close(entry.account.id)
        fresh = _index(s)
        return {"closed": _account_row(fresh.entries[entry.account.id], fresh)}


@_tool_errors
def reopen_account(account: AccountRef) -> dict[str, Any]:
    """Reopen a closed account with everything inside it, and the groups above it."""
    with services() as s:
        entry = _index(s).find(account)
        s.accounts.reopen(entry.account.id)
        fresh = _index(s)
        return {"reopened": _account_row(fresh.entries[entry.account.id], fresh)}


@_tool_errors
def merge_accounts(
    from_account: Annotated[AccountRef, Field(description="The account to fold away (it is deleted afterwards)")],
    into_account: Annotated[AccountRef, Field(description="The account that takes over everything")],
    dry_run: DryRun = False,
) -> dict[str, Any]:
    """Make one account part of another, e.g. two accounts that turned out to be the same bank account: all its
    entries and recurring rules become the other's, its balance moves with them, and it is deleted. Both must be
    plain accounts under the same top-level account. It cannot be undone, so call it with dry_run=true first, tell
    the user what would move, and only merge after their go-ahead. (Categories are merged with merge_categories.)"""
    with services() as s:
        index = _index(s)
        source = index.find(from_account)
        target = index.find(into_account)
        done = s.accounts.merge(source.account.id, target.account.id, dry_run)
        out = {
            "dry_run": done.dry_run,
            "merged": done.merged,
            "from": done.source,
            "into": done.into,
            "balance_moved": text(done.balance_moved),
            "entries_moved": done.entries_moved,
            "recurring_rules_moved": done.recurring_rules_moved,
        }
        if done.merged:
            out["into_id"] = str(target.account.id)
        return out


@_tool_errors
def create_recurring(
    amount: Annotated[
        Amount | None,
        Field(description="How much leaves the 'from' account each time (a simple rule; not with postings)"),
    ] = None,
    from_account: Annotated[AccountRef | None, Field(description="A simple rule: where the money comes from")] = None,
    to_account: Annotated[AccountRef | None, Field(description="A simple rule: where it goes")] = None,
    frequency: Annotated[
        Literal["daily", "weekly", "monthly", "yearly"], Field(description="The unit between occurrences")
    ] = "monthly",
    every: Annotated[int, Field(ge=1, le=366, description="Every N units: 2 with weekly is fortnightly")] = 1,
    start_date: Annotated[
        date | None,
        Field(description="First occurrence, YYYY-MM-DD; today when left out. Past dates are recorded right away"),
    ] = None,
    end_date: Annotated[date | None, Field(description="Last possible occurrence; none when left out")] = None,
    payee: Annotated[str | None, Field(max_length=40)] = None,
    note: Annotated[str | None, Field(max_length=200)] = None,
    category: CategoryParam = None,
    tags: TagsParam = None,
    postings: Annotated[
        list[PostingIn] | None,
        Field(
            min_length=2,
            description="Instead of from, to and amount: a split over several accounts, like record_split (debits must equal credits)",
        ),
    ] = None,
) -> dict[str, Any]:
    """Set up a transaction that finode records by itself on a schedule (rent, salary, a subscription).
    Give from_account, to_account and amount for a simple one, or postings for a split (a salary with
    deductions, a bill over several categories). Check list_recurring first so you don't create a duplicate."""
    with services() as s:
        index = _index(s)
        if postings:
            if any(v is not None for v in (amount, from_account, to_account)):
                raise ToolError("give either from_account, to_account and amount, or postings, not both!")
            source = target = None
            if category:
                raise ToolError("with postings, name the category on each row, not on the rule!")
            rows = _postings(postings, _places(s))
            shape: dict[str, Any] = {
                "postings": [
                    {"account_id": r.account_id, "side": r.side, "amount": r.amount, "category_id": r.category_id}
                    for r in rows
                ]
            }
        else:
            if amount is None or from_account is None or to_account is None:
                raise ToolError("give from_account, to_account and amount, or postings!")
            places = _places(s)
            source, target = places.find(from_account), places.find(to_account)
            shape = {
                "from_account_id": source.account,
                "to_account_id": target.account,
                "amount": amount,
                "category_id": _category_id(places, category) or target.category or source.category,
            }
        created = s.recurring.create(
            RecurringCreate(
                **shape,
                payee=payee,
                comment=note,
                tags=tags or [],
                frequency=frequency,
                every=every,
                start_date=start_date or _today(),
                end_date=end_date,
            )
        )
        s.recurring.process_due()
        rule = s.recurring.read(created.id)
        if rule is None:
            raise ToolError("the recurring transaction was not saved")
        what = (
            {"from": source.path, "to": target.path, "amount": text(rule.amount)}
            if source is not None and target is not None
            else {
                "postings": [
                    {"account": index.where(p.target, p.category_id)[0], "side": p.side.value, "amount": text(p.amount)}
                    for p in rule.postings
                ]
            }
        )
        return {
            "created": {
                "id": str(rule.id),
                **what,
                **({"tags": rule.tags} if rule.tags else {}),
                "every": f"{rule.every} {rule.frequency}" if rule.every != 1 else rule.frequency,
                "next_due": rule.next_date.isoformat() if rule.active else None,
            }
        }


@_tool_errors
def stop_recurring(
    recurring_id: Annotated[str, Field(description="The id from list_recurring")],
) -> dict[str, Any]:
    """Pause a recurring transaction: nothing more is recorded until the user resumes it in finode.
    What it already recorded is kept."""
    with services() as s:
        recurring_uuid = _recurring_id(recurring_id)
        rule = s.recurring.set_active(recurring_uuid, False)
        if rule is None:
            raise ToolError("no recurring transaction has that id!")
        return {"paused": str(rule.id)}


@_tool_errors
def skip_recurring_occurrence(
    recurring_id: Annotated[str, Field(description="The id from list_recurring")],
) -> dict[str, Any]:
    """Leave out the next occurrence of a running recurring transaction (a month without the subscription):
    nothing is recorded for it and the rule carries on with the one after. Only when the user asks."""
    with services() as s:
        recurring_uuid = _recurring_id(recurring_id)
        before = s.recurring.read(recurring_uuid)
        if before is None:
            raise ToolError("no recurring transaction has that id!")
        rule = s.recurring.skip_next(recurring_uuid)
        if rule is None:
            raise ToolError("no recurring transaction has that id!")
        return {
            "skipped": before.next_date.isoformat(),
            "next_due": rule.next_date.isoformat() if rule.active else None,
        }


def _today() -> date:
    return local_today()


# ---- prompts ---------------------------------------------------------------------------------------


def monthly_review(month: Annotated[str | None, Field(description="YYYY-MM; this month when left out")] = None) -> str:
    """Review a month: where the money came from and where it went."""
    period = f"the month {month}" if month else "this month so far"
    return (
        f"Give me a short review of {period} in finode. Use get_overview for money in and out and cash on hand, "
        "spending_breakdown for expenses and income by account (compare with the month before), "
        "and search_transactions for the largest expenses. Point out anything unusual. Keep it brief."
    )


def _month(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value + "-01") if len(value.strip()) == 7 else date.fromisoformat(value.strip())
    except ValueError:
        raise ToolError(f"'{value}' is not a month: use YYYY-MM!") from None


def _spending(s: Services, text: str) -> CategoryRead:
    """The open spending category a budget tool names (its path, with or without the journal's Expenses: in front)."""
    _kind, name = Places._category_text(text)
    return _categories(s).find(name, kind="spending", open_only=True)


def _budget(data: BudgetRead) -> dict[str, Any]:
    return {
        "month": data.month.strftime("%Y-%m"),
        "currency": data.currency,
        "ready_to_assign": text(data.ready_to_assign),
        "assigned_this_month": text(data.assigned),
        "spent_this_month": text(data.activity),
        "available_total": text(data.available),
        **({"assigned_to_later_months": text(data.assigned_to_later_months)} if data.assigned_to_later_months else {}),
        **(
            {
                "money_in_accounts": text(data.money_in_accounts),
                "reserved_for_card_bills": text(data.reserved_for_cards),
                "credit_cards": [
                    {
                        "card_id": str(c.account_id),
                        "card": c.path,
                        "to_pay": text(c.owed),
                        "charged_this_month": text(c.charged),
                        "paid_this_month": text(c.paid),
                    }
                    for c in data.cards
                ],
            }
            if data.cards
            else {}
        ),
        "overspent_last_month": text(data.overspent_last_month),
        "budget_accounts": data.budget_accounts,
        "categories": [
            {
                "category_id": str(line.category_id),
                "category": line.name,
                "assigned": text(line.assigned),
                "spent": text(line.activity),
                "available": text(line.available),
                **({"overspent_last_month": text(line.overspent_last_month)} if line.overspent_last_month else {}),
            }
            for line in data.lines
        ],
        **(
            {"note_accounts": "The user has no account yet: add a Cash or a Credit account."}
            if not data.budget_accounts
            else {}
        ),
    }


@_tool_errors
def get_budget(
    month: Annotated[str | None, Field(description="YYYY-MM; this month by default")] = None,
) -> dict[str, Any]:
    """The envelope budget for a month: what is still ready to assign, and for each expense category what
    was assigned this month, what was spent and what is available (leftovers carry over; a category overspent last month starts at zero and that amount was already taken out of ready to assign)."""
    with services() as s:
        return _budget(s.budget.view(_month(month)))


@_tool_errors
def assign_to_category(
    category: Annotated[str, Field(description="A spending category, e.g. Groceries or Expenses:Groceries")],
    amount: Annotated[
        Decimal, Field(ge=0, description="The month's total for the category (replaces what was assigned; 0 clears it)")
    ],
    month: Annotated[str | None, Field(description="YYYY-MM; this month by default")] = None,
) -> dict[str, Any]:
    """Give money a job: set how much of a month is assigned to a category. This is a plan only; no transaction
    is recorded. Check get_budget first so you don't assign more than is ready to assign."""
    with services() as s:
        entry = _spending(s, category)
        return _budget(s.budget.assign(_month(month), entry.id, amount))


@_tool_errors
def copy_budget_from_previous_month(
    month: Annotated[str | None, Field(description="The month to fill, YYYY-MM; this month by default")] = None,
) -> dict[str, Any]:
    """Assign a month what each category got the month before, for categories with nothing assigned yet
    (nothing is overwritten). A quick way to start a month; check get_budget afterwards."""
    with services() as s:
        return _budget(s.budget.copy_previous(_month(month)))


@_tool_errors
def move_budget_money(
    from_category: Annotated[str, Field(description="The expense category the money is available in")],
    to_category: Annotated[str, Field(description="The expense category that should get it")],
    amount: Annotated[Decimal, Field(gt=0, description="At most what is available in the first category")],
    month: Annotated[str | None, Field(description="YYYY-MM; this month by default")] = None,
) -> dict[str, Any]:
    """Move assigned money from one category to another. It does not change what is ready to assign."""
    with services() as s:
        source, target = _spending(s, from_category), _spending(s, to_category)
        return _budget(s.budget.move(_month(month), source.id, target.id, amount))


def _day(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise ToolError(f"'{value}' is not a day: use YYYY-MM-DD!") from None


def _envelope_row(e: EnvelopeRead) -> dict[str, Any]:
    return {
        "envelope_id": str(e.category_id),
        "envelope": e.name,
        "balance": text(e.balance),
        **({"short": True} if e.short else {}),
        **({"last_fill": text(e.last_fill)} if e.last_fill is not None else {}),
        **({"closed": True} if e.closed else {}),
    }


@_tool_errors
def get_envelopes(
    as_of: Annotated[str | None, Field(description="YYYY-MM-DD; today by default")] = None,
) -> dict[str, Any]:
    """The envelopes: what is in each one now (balances carry forward for ever; a short one is below zero until money
    is moved in) and Unallocated, the money in the budget's accounts not in any envelope yet. Envelopes are the
    spending categories: spending in one comes out of its envelope."""
    with services() as s:
        data = s.envelopes.view(_day(as_of))
        return {
            "as_of": data.as_of.isoformat(),
            "currency": data.currency,
            "unallocated": text(data.unallocated),
            "in_envelopes": text(data.in_envelopes),
            "money_in_budget_accounts": text(data.cash),
            **({"short_total": text(data.short_total)} if data.short_total else {}),
            "envelopes": [_envelope_row(e) for e in data.envelopes],
        }


@_tool_errors
def get_envelope(
    envelope: Annotated[str, Field(description="An envelope (spending category), e.g. Groceries")],
    limit: Annotated[int, Field(ge=1, le=200, description="How many register lines, newest first")] = 30,
) -> dict[str, Any]:
    """One envelope and its register, newest first: fills, moves in and out, and each spend, with what was in the
    envelope after each line."""
    with services() as s:
        found = _spending(s, envelope)
        data = s.envelopes.detail(found.id)
        return {
            **_envelope_row(data.envelope),
            "currency": data.currency,
            "lines": [
                {
                    "date": line.date.isoformat(),
                    "kind": line.kind,
                    "amount": text(line.amount),
                    "balance_after": text(line.balance),
                    **({"move_id": str(line.move_id)} if line.move_id else {}),
                    **({"other_envelope": line.other_name} if line.other_name else {}),
                    **({"transaction_id": str(line.transaction_id)} if line.transaction_id else {}),
                    **({"payee": line.payee} if line.payee else {}),
                    **({"note": line.note} if line.note else {}),
                }
                for line in data.lines[:limit]
            ],
        }


@_tool_errors
def fill_envelope(
    envelope: Annotated[str, Field(description="The envelope to put money in, e.g. Groceries")],
    amount: Annotated[Decimal, Field(gt=0, description="How much to move from Unallocated into it")],
    date: OptionalDate = None,
    note: Annotated[str | None, Field(description="An optional note")] = None,
) -> dict[str, Any]:
    """Put money from Unallocated into an envelope. Nothing is recorded in the books: this only says what the money is
    for. Check get_envelopes first so you don't put in more than is unallocated, unless asked."""
    with services() as s:
        target = _spending(s, envelope)
        s.envelopes.move(EnvelopeMoveCreate(date=date, to_category_id=target.id, amount=amount, note=note))
        return _envelope_row(next(e for e in s.envelopes.view().envelopes if e.category_id == target.id)) | {
            "unallocated": text(s.envelopes.view().unallocated)
        }


@_tool_errors
def move_envelope_money(
    amount: Annotated[Decimal, Field(gt=0, description="How much to move")],
    from_envelope: Annotated[
        str | None, Field(description="The envelope to take it from; leave out to take it from Unallocated")
    ] = None,
    to_envelope: Annotated[
        str | None, Field(description="The envelope to put it in; leave out to give it back to Unallocated")
    ] = None,
    allow_short: Annotated[
        bool, Field(description="Take out more than the envelope holds (it goes short); only when the user says so")
    ] = False,
    date: OptionalDate = None,
) -> dict[str, Any]:
    """Move money between two envelopes, or between an envelope and Unallocated (cover a short envelope, take back
    what is not needed). Nothing is recorded in the books."""
    with services() as s:
        source = _spending(s, from_envelope) if from_envelope else None
        target = _spending(s, to_envelope) if to_envelope else None
        s.envelopes.move(
            EnvelopeMoveCreate(
                date=date,
                from_category_id=source.id if source else None,
                to_category_id=target.id if target else None,
                amount=amount,
                allow_short=allow_short,
            )
        )
        data = s.envelopes.view()
        ids = {i.id for i in (source, target) if i is not None}
        return {
            "unallocated": text(data.unallocated),
            "envelopes": [_envelope_row(e) for e in data.envelopes if e.category_id in ids],
        }


@_tool_errors
def get_status() -> dict[str, Any]:
    """What this connection is and may do: its access level, the user's currency and today's date, how much
    is in the books, when they last changed and how much room is left. Call it first when unsure."""
    with services() as s:
        owner = s.owner
        used = s.transactions.recorded_today()
        per_day = settings.max_transactions_per_day
        last = s.transactions.last_change()
        return {
            "app_version": VERSION,
            "connection": {
                "name": owner.name,
                "access": TokenScope.LABELS.get(owner.scope, owner.scope),
                "can_change_things": TokenScope.can_write(owner.scope),
                "can_change_accounts": TokenScope.can_manage(owner.scope),
            },
            "currency": s.accounts.currency().code,
            "today": _today().isoformat(),
            "books": {
                "accounts": len(s.accounts.list()),
                "transactions": s.transactions.count(),
                "last_change": last.isoformat() if last else None,
            },
            "limits": {
                "accounts": settings.max_accounts or None,
                "transactions": settings.max_transactions or None,
                "new_transactions_per_day": per_day or None,
                "new_transactions_left_today": max(per_day - used, 0) if per_day else None,
                "postings_per_transaction": settings.max_postings_per_transaction or None,
            },
        }


@_tool_errors
def check_books(as_of: str | None = None) -> dict[str, Any]:
    """Check that the books are sound: debits equal credits in every transaction and overall.
    Returns the trial balance (debits and credits per account) and any problems found.
    as_of: a day (YYYY-MM-DD), today by default."""
    try:
        day = date.fromisoformat(as_of) if as_of else None
    except ValueError:
        raise ToolError(f"'{as_of}' is not a date: use YYYY-MM-DD!") from None
    with services() as s:
        trial = s.reports.trial_balance(day)
        return {
            "as_of": trial.as_of.isoformat(),
            "balanced": trial.balanced,
            "problems": trial.problems,
            "currency": trial.currency,
            "total_debit": text(trial.debit),
            "total_credit": text(trial.credit),
            "accounts": [
                {"account": line.account, "debit": text(line.debit), "credit": text(line.credit)}
                for line in trial.lines
            ],
        }


@_tool_errors
def resume_recurring(
    recurring_id: Annotated[str, Field(description="The id from list_recurring")],
) -> dict[str, Any]:
    """Resume a paused recurring transaction. What fell due while it was paused is not recorded late; it carries on
    from the next occurrence."""
    with services() as s:
        recurring_uuid = _recurring_id(recurring_id)
        rule = s.recurring.set_active(recurring_uuid, True)
        if rule is None:
            raise ToolError("no recurring transaction has that id!")
        return {"resumed": str(rule.id), "next_due": rule.next_date.isoformat() if rule.active else None}


# Changing accounts: only on a connection allowed to manage them (the others list these tools but they refuse).
@_tool_errors
def rename_tag(
    tag: Annotated[str, Field(description="The tag's current name")],
    new_name: Annotated[str, Field(description="Its new name; when that is another tag the two become one")],
) -> dict[str, Any]:
    """Rename a tag on every entry that has it (fix a spelling). When the new name is already a tag, the two are merged.
    Ask the user first: it changes many entries at once."""
    with services() as s:
        uses = s.transactions.rename_tag(tag, new_name)
        return {"renamed": clean_name(tag), "to": clean_name(new_name), "entries_with_it_now": uses}


@_tool_errors
def merge_tags(
    source: Annotated[str, Field(description="The tag to fold away")],
    target: Annotated[str, Field(description="The existing tag that keeps the entries")],
) -> dict[str, Any]:
    """Put every entry of one tag under another existing tag and remove the first. Ask the user first."""
    with services() as s:
        uses = s.transactions.merge_tags(source, target)
        return {"merged": clean_name(source), "into": clean_name(target), "entries_with_it_now": uses}


@_tool_errors
def delete_tag(tag: Annotated[str, Field(description="The tag to remove")]) -> dict[str, Any]:
    """Take a tag off every entry and remove it. The entries themselves stay. Ask the user to confirm first."""
    with services() as s:
        return {"deleted": clean_name(tag), "entries_it_was_on": s.transactions.delete_tag(tag)}


# ---- categories ------------------------------------------------------------------------------------


def _category_row(c: CategoryRead) -> dict[str, Any]:
    return {
        "id": str(c.id),
        "name": c.name,
        "kind": c.kind,
        "icon": c.icon,
        **({"closed": c.closed_on.isoformat()} if c.closed_on else {}),
        **({"details": c.details} if c.details else {}),
    }


@_tool_errors
def list_categories(
    kind: Annotated[
        Literal["spending", "earning"] | None, Field(description="Only spending categories, or only earning ones")
    ] = None,
    include_closed: Annotated[bool, Field(description="Also list categories the user has closed")] = False,
) -> dict[str, Any]:
    """The user's categories: what money was for. Spending categories (Food, Rent, EMI) are what the budget plans
    against; earning ones (Salary, Interest) label income. Categories are one flat list; each has an id and a name.
    Give a name to the category parameter of record_transaction and the other tools."""
    with services() as s:
        return {"categories": [_category_row(c) for c in s.categories.list(kind, include_closed)]}


def _icon(name: str) -> str:
    """A category icon the tools were given, refused with where to find the names."""
    try:
        return check_icon(name)
    except ValueError as e:
        raise ToolError(f"{e} (see list_category_icons)") from None


@_tool_errors
def list_category_icons() -> dict[str, Any]:
    """The icons a category can have, in the groups the app shows them in. create_category and update_category take
    one of these names."""
    return {"groups": [{"name": name, "icons": list(icons)} for name, icons in ICON_GROUPS]}


@_tool_errors
def create_category(
    name: Annotated[str, Field(max_length=40, description="The new category's name")],
    kind: Annotated[Literal["spending", "earning"], Field(description="Spending (budgeted) or earning (income)")],
    icon: Annotated[
        str,
        Field(
            max_length=40,
            description="Its icon, a name from list_category_icons: the one the person names, else the closest",
        ),
    ],
    details: Annotated[str | None, Field(max_length=200, description="What it is for")] = None,
) -> dict[str, Any]:
    """Make a category (categories are one flat list) with its icon. Check list_categories first."""
    with services() as s:
        made = s.categories.create(CategoryCreate(name=name, kind=kind, details=details, icon=_icon(icon)))
        return {"created": _category_row(made)}


@_tool_errors
def update_category(
    category: Annotated[str, Field(description="The category's path or id")],
    name: Annotated[str | None, Field(max_length=40, description="New name")] = None,
    details: Annotated[str | None, Field(max_length=200, description="New note; an empty string clears it")] = None,
    icon: Annotated[str | None, Field(max_length=40, description="New icon, a name from list_category_icons")] = None,
) -> dict[str, Any]:
    """Rename a category, or change its note or its icon. Its id never changes."""
    with services() as s:
        found = _categories(s).find(category)
        fields: dict[str, Any] = {}
        if name is not None:
            fields["name"] = name
        if details is not None:
            fields["details"] = details.strip() or None
        if icon is not None:
            fields["icon"] = _icon(icon)
        if not fields:
            raise ToolError("nothing to change: give name, details or icon!")
        return {"updated": _category_row(s.categories.update(found.id, CategoryUpdate(**fields)))}


@_tool_errors
def close_category(category: Annotated[str, Field(description="The category's path or id")]) -> dict[str, Any]:
    """Close a category: it stays in the history but can no longer be used. The user can reopen it."""
    with services() as s:
        return {"closed": _category_row(s.categories.close(_categories(s).find(category).id))}


@_tool_errors
def reopen_category(category: Annotated[str, Field(description="The category's path or id")]) -> dict[str, Any]:
    """Reopen a closed category with the categories in it, and the group it is in, so it can be used again."""
    with services() as s:
        return {"reopened": _category_row(s.categories.reopen(_categories(s).find(category).id))}


@_tool_errors
def merge_categories(
    category: Annotated[str, Field(description="The category to fold away (path or id)")],
    into: Annotated[str, Field(description="The category that takes its entries, plan and rules (path or id)")],
    dry_run: DryRun = False,
) -> dict[str, Any]:
    """Make one category part of another of the same kind: its entries, labelled lines, planned amounts and recurring
    rules become the other's and it goes. With dry_run=true nothing changes and the answer says what would move."""
    with services() as s:
        index = _categories(s)
        source = index.find(category)
        target = index.find(into, kind=source.kind)
        result = s.categories.merge(source.id, target.id, dry_run)
        return {
            "dry_run": dry_run,
            "merged": result.merged,
            "from": source.name,
            "into": target.name,
            "entries_moved": result.entries_moved,
            "plan_months_moved": result.plan_months_moved,
            "recurring_rules_moved": result.recurring_rules_moved,
        }


MANAGE_TOOLS: list[tuple[Callable, ToolAnnotations]] = [
    (update_category, IDEMPOTENT_WRITE),
    (close_category, IDEMPOTENT_WRITE),
    (reopen_category, IDEMPOTENT_WRITE),
    (merge_categories, DESTRUCTIVE),
    (rename_tag, IDEMPOTENT_WRITE),
    (merge_tags, DESTRUCTIVE),
    (delete_tag, DESTRUCTIVE),
    (update_account, IDEMPOTENT_WRITE),
    (close_account, IDEMPOTENT_WRITE),
    (reopen_account, IDEMPOTENT_WRITE),
    (merge_accounts, DESTRUCTIVE),
]

READ_TOOLS = [
    get_status,
    get_overview,
    get_net_worth,
    list_accounts,
    get_account,
    search_transactions,
    get_transaction,
    list_tags,
    list_categories,
    list_category_icons,
    payee_defaults,
    check_balance,
    get_card_bill,
    spending_breakdown,
    list_recurring,
    check_books,
    get_budget,
    get_envelopes,
    get_envelope,
]
WRITE_TOOLS = [
    (record_transaction, WRITE),
    (record_split, WRITE),
    (record_transactions, WRITE),
    (update_transaction, IDEMPOTENT_WRITE),
    (delete_transaction, DESTRUCTIVE),
    (create_account, WRITE),
    (create_category, WRITE),
    (create_recurring, WRITE),
    (stop_recurring, IDEMPOTENT_WRITE),
    (skip_recurring_occurrence, WRITE),
    (resume_recurring, IDEMPOTENT_WRITE),
    (assign_to_category, IDEMPOTENT_WRITE),
    (move_budget_money, WRITE),
    (copy_budget_from_previous_month, IDEMPOTENT_WRITE),
    (fill_envelope, WRITE),
    (move_envelope_money, WRITE),
]


READ_ONLY_MESSAGE = (
    "This connection is read-only, so nothing was changed. The user can allow changes in finode under "
    "Profile > AI assistants (Change access), and then you can try again."
)
NO_MANAGE_MESSAGE = (
    "This connection may record and change transactions but not manage accounts, categories or tags, so nothing was changed. The user "
    "can allow it in finode under Profile > AI assistants (Change access, read, write & manage accounts), and then "
    "you can try again."
)
NO_MANAGE_NOTE = (
    "\nThis connection can change transactions but not manage accounts, categories or tags: the tools that rename, "
    "move, close, reopen or merge them, or delete a tag, are listed but always refuse (except a merge with "
    "dry_run=true, which only checks). If the user asks for that, say so and tell them to allow it in finode under "
    "Profile > AI assistants.\n"
)
MANAGE_NOTE = (
    "\nThis connection may also change accounts, categories and tags (rename, move, close, reopen and merge them, and "
    "delete a tag), but never delete an account or a category. These changes affect how the user's whole history is "
    "organised: say what you will do and get the user's go-ahead first, and use dry_run where a tool has it.\n"
)
READ_ONLY_NOTE = (
    "\nThis connection is read-only: the tools that change things are listed but always refuse (except with "
    "dry_run=true, which only checks). If the user asks for a change, say so and tell them to allow read & write "
    "access in finode under Profile > AI assistants.\n"
)


def _refused(fn: Callable, message: str = READ_ONLY_MESSAGE, why: str = "this connection is read-only") -> Callable:
    """The same tool for a connection that may not use it: it keeps its name and arguments but only explains."""

    @wraps(fn)
    def refuse(*args, **kwargs):
        if kwargs.get("dry_run") is True:
            return fn(*args, **kwargs)  # only checks: nothing is changed, so a connection may always ask
        raise ToolError(message)

    summary = (fn.__doc__ or fn.__name__).strip().splitlines()[0]
    can_check = "dry_run" in fn.__annotations__
    refuse.__doc__ = (
        f"Unavailable: {why}{' (dry_run=true still works)' if can_check else ''}. (Would otherwise: {summary})"
    )
    return refuse


def build_server(access: str = TokenScope.WRITE) -> MCPServer:
    """The server for one access level: read, write, or manage (write and changing accounts)."""
    notes = {TokenScope.READ: READ_ONLY_NOTE, TokenScope.WRITE: NO_MANAGE_NOTE, TokenScope.MANAGE: MANAGE_NOTE}
    server = MCPServer(
        name="finode",
        title="finode",
        instructions=INSTRUCTIONS + notes[access],
        website_url="https://finode.bijesh.me",
    )
    for fn in READ_TOOLS:
        server.add_tool(fn, annotations=READ)
    for fn, annotations in WRITE_TOOLS:
        server.add_tool(fn if TokenScope.can_write(access) else _refused(fn), annotations=annotations)
    for fn, annotations in MANAGE_TOOLS:
        if TokenScope.can_manage(access):
            server.add_tool(fn, annotations=annotations)
        else:
            refused = READ_ONLY_MESSAGE if access == TokenScope.READ else NO_MANAGE_MESSAGE
            why = (
                "this connection is read-only"
                if access == TokenScope.READ
                else "this connection may not manage accounts, categories or tags"
            )
            server.add_tool(_refused(fn, refused, why), annotations=annotations)
    server.prompt()(monthly_review)
    return server
