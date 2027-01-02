"""Where the Add screen starts: the rows, the kind and the amount of a new entry (blank, from the page of an account, a
category or a tag, a repeat, a related entry, a card bill to pay, money to or from a contact) or of one being edited. The finode app's form
view (/api/views/entry-form) starts from here."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from uuid import UUID

from ...models.contact import Contact
from ...models.transaction import PostingSide
from ...schemas.shared_expense import SharedExpenseRead
from ...schemas.shared_income import SharedIncomeRead
from ...schemas.transaction import PostingBase, PostingCreate, TransactionRead
from ...tags import clean_name
from ..contacts.contact import ContactService
from ..contacts.expense_sharing import ExpenseSharingService
from ..contacts.income_sharing import IncomeSharingService
from ..contacts.transfer import TransferService
from ..ledger.account import AccountService
from ..ledger.account_tree import build_tree
from ..ledger.category import CategoryService
from ..ledger.transaction import TransactionService
from ..pages.transaction_rows import AccountIndex, TransactionRow, related_info
from .entry import infer_kind, root_of


def form_rows(
    postings: Iterable[PostingBase | PostingCreate],
    side: PostingSide,
    account_id: UUID | None = None,
    roots: dict[UUID, str] | None = None,
    contact_of: Mapping[UUID, UUID] | None = None,
) -> list[dict]:
    """The rows of one side of the form: the transaction's own postings, or one blank row (maybe with an account).
    A line on Expenses or Income is picked by its category, which is what the row shows; one with none (interest added
    to a loan, which stays outside the budget) shows nothing chosen."""
    found = [
        {
            "posting": p,
            "account": p.category_id
            if roots and root_of(roots, p.account_id) in ("Expenses", "Income")
            else (contact_of or {}).get(p.account_id, p.account_id)  # a person's account shows as the person
            if p.account_id is not None
            else None,
        }
        for p in postings
        if p.side == side
    ]
    return found or [{"posting": None, "account": account_id}]


@dataclass
class EntryStart:
    """Where the form starts. `rows` are form_rows' dicts (`posting`, `account`: the account, category or person the row
    shows)."""

    kind: str
    total: Decimal | str
    from_rows: list[dict]
    to_rows: list[dict]
    payee: str = ""
    comment: str = ""
    tags: list[str] = field(default_factory=list)
    related: TransactionRow | None = None
    # Money with a contact kept outside the budget (their Outside account).
    outside: bool = False


def _amount(text: str) -> str:
    try:
        return str(Decimal(text.replace(",", "").strip())) if text.strip() else ""
    except InvalidOperation:
        return ""


def _tag(text: str) -> list[str]:
    """The tag whose page the entry is started from; what cannot be a tag is left out."""
    try:
        return [clean_name(text)]
    except ValueError:
        return []


def new_start(
    accounts: AccountService,
    categories: CategoryService,
    transactions: TransactionService,
    contacts: ContactService,
    account: UUID | None = None,
    category: UUID | None = None,
    repeat: UUID | None = None,
    related: UUID | None = None,
    pay: UUID | None = None,
    amount: str = "",
    move: str = "",
    with_contact: UUID | None = None,
    outside: bool = False,
    tag: str = "",
) -> EntryStart:
    """A new entry: blank, or opened from an account, a category or a tag, as a repeat of an entry (dated today), related to
    one, to pay a card or loan, or to lend, borrow or settle with a contact (inside the budget, or `outside` it).
    LookupError for what is not the person's."""
    all_accounts = accounts.list()
    roots = {n.account.id: r.account.name for r in build_tree(all_accounts) for n in r.walk()}
    if repeat is not None:
        again = transactions.read(repeat)
        if again is None:
            raise LookupError("transaction not found")
        # A repeat is a new entry dated today: no line keeps the old entry's posting day.
        lines = [p.model_copy(update={"posted_on": None}) for p in again.postings]
        return EntryStart(
            kind=infer_kind(lines, roots),
            total=sum((p.amount for p in lines if p.side == PostingSide.DEBIT), Decimal(0)),
            from_rows=form_rows(lines, PostingSide.CREDIT, roots=roots),
            to_rows=form_rows(lines, PostingSide.DEBIT, roots=roots),
            payee=again.payee or "",
            comment=again.comment or "",
            tags=list(again.tags or []),
        )
    linked = None
    if related is not None:
        linked = related_info(
            transactions, AccountIndex.build(all_accounts, categories.list(include_closed=True)), related
        )
        if linked is None:
            raise LookupError("transaction not found")
    from_id = to_id = None
    kind = {"Income": "income", "Equity": "other"}.get(roots.get(account, "") if account else "", "expense")
    if account is not None and account in roots:
        from_id = account  # the money leaves the account the entry is started from
    total = ""
    if pay is not None and roots.get(pay) == "Liabilities":
        to_id, kind, total = pay, "transfer", _amount(amount)
    if move in ("lend", "borrow", "settle") and with_contact is not None:
        contact = contacts.read(with_contact)
        if contact is None:
            raise LookupError("contact not found")
        kind = "transfer"
        receivable = contact.receivable_outside if outside else contact.receivable
        payable = contact.payable_outside if outside else contact.payable
        # Settle: they pay you what they owe, or you pay what you owe them.
        pays_you = move == "borrow" or (move == "settle" and receivable > 0)
        from_id, to_id = (contact.id, None) if pays_you else (None, contact.id)
        if move == "settle":
            total = str(receivable if pays_you else payable)
    chosen = categories.read(category) if category is not None else None
    if chosen is not None and chosen.closed_on is None:
        if chosen.kind == "expense":
            to_id = chosen.id
        else:
            from_id, kind = chosen.id, "income"
    return EntryStart(
        kind=kind,
        total=total,
        from_rows=form_rows([], PostingSide.CREDIT, from_id),
        to_rows=form_rows([], PostingSide.DEBIT, to_id),
        tags=_tag(tag),
        related=linked,
        outside=outside and move in ("lend", "borrow", "settle") and with_contact is not None,
    )


@dataclass
class EditStart(EntryStart):
    """An entry being edited, with what the contacts services made of it."""

    transaction: TransactionRead | None = None
    mode: str = "simple"  # "split": a bill or income shared with contacts
    bill: SharedExpenseRead | None = None
    shared_income: SharedIncomeRead | None = None
    payee_contact: Contact | None = None
    # An entry another way of recording looks after (a settlement, an opening balance with a contact): their page.
    contact_page: UUID | None = None
    keep_contacts: set[UUID] = field(default_factory=set)


def edit_start(
    transaction_id: UUID,
    accounts: AccountService,
    categories: CategoryService,
    transactions: TransactionService,
    contacts: ContactService,
    transfers: TransferService,
    expenses: ExpenseSharingService,
    incomes: IncomeSharingService,
) -> EditStart:
    """An entry being edited. A loan or borrowing is edited here (the person shows on its side) and so is a bill or income
    shared with contacts (its shares, as entered); anything else a person made says whose page looks after it. A gift is an
    ordinary entry that names the person as its payee. LookupError for an entry that is not the person's."""
    transaction = transactions.read(transaction_id)
    if transaction is None:
        raise LookupError("transaction not found")
    contact_of: dict[UUID, UUID] = {}
    party = contacts.made_of(transaction_id)
    purposes = {r.purpose for r in party}
    bill = shared_income = None
    if party:
        if purposes == {"expense"}:
            bill = expenses.of_entry(transaction_id)
        if purposes == {"income"}:
            shared_income = incomes.read(transaction_id)
        # A bill a friend paid part of (recorded before 2026-12-22) is not one the form can say: their page reverses it.
        by_others = bill is not None and bill.paid_by_others
        if by_others or (bill is None and shared_income is None and not purposes <= {"loan", "borrowing"}):
            return EditStart(
                kind="other",
                total="",
                from_rows=[],
                to_rows=[],
                transaction=transaction,
                contact_page=party[0].contact_id,
            )
        contact_of = contacts.contact_by_account()
    roots = {n.account.id: r.account.name for r in build_tree(accounts.list()) for n in r.walk()}
    start = EditStart(
        kind=infer_kind(transaction.postings, roots),
        total=sum((p.amount for p in transaction.postings if p.side == PostingSide.DEBIT), Decimal(0)),
        from_rows=form_rows(transaction.postings, PostingSide.CREDIT, roots=roots, contact_of=contact_of),
        to_rows=form_rows(transaction.postings, PostingSide.DEBIT, roots=roots, contact_of=contact_of),
        payee=transaction.payee or "",
        comment=transaction.comment or "",
        tags=list(transaction.tags or []),
        related=related_info(
            transactions,
            AccountIndex.build(accounts.list(), categories.list(include_closed=True)),
            transaction.related_id,
        ),
        transaction=transaction,
        keep_contacts={r.contact_id for r in party},
        outside=bool(party) and any(p.account_id in contacts.outside_accounts() for p in transaction.postings),
    )
    if bill is not None:
        start.total, start.mode, start.kind, start.bill = bill.total_amount, "split", "expense", bill
    elif shared_income is not None:
        start.total, start.mode, start.kind, start.shared_income = (
            shared_income.total_amount,
            "split",
            "income",
            shared_income,
        )
    if bill is not None:  # the accounts you paid from, and your own share on its categories: contacts are in the share
        theirs = set(contact_of)
        start.to_rows = form_rows(
            [p for p in transaction.postings if p.account_id not in theirs], PostingSide.DEBIT, roots=roots
        )
    elif shared_income is not None:
        start.from_rows, start.to_rows = form_rows([], PostingSide.CREDIT), form_rows([], PostingSide.DEBIT)
    named = transfers.gift_of(transaction_id)
    start.payee_contact = contacts.get(named) if named else None
    return start
