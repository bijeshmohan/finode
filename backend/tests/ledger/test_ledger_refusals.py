"""What the ledger's services refuse, and that they notice books that are not sound and saves that fail half way."""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from finode.config import settings
from finode.models.account import Account
from finode.models.transaction import PostingSide
from finode.schemas.account import AccountBase, AccountCreate, AccountUpdate
from finode.schemas.transaction import PostingCreate, TransactionCreate, TransactionUpdate
from finode.services.ledger.account import AccountInUseError, AccountService
from finode.services.ledger.envelope_split import mixed_shares, spends_from_categories
from finode.services.ledger.simple import label_simple
from finode.services.pages.transaction_rows import AccountIndex, origin_label
from tests.books import category
from tests.svc import services

DAY = date(2026, 3, 1)
GONE = UUID("00000000-0000-4000-8000-0000000000aa")
DEBIT, CREDIT = PostingSide.DEBIT, PostingSide.CREDIT


def broken(*args, **kwargs):
    raise RuntimeError("the database went away")


@pytest.fixture
def places(client) -> dict[str, UUID]:
    def account(name, key, **extra) -> UUID:
        return UUID(client.post("/api/accounts/", json={"name": name, "type": key, **extra}).json()["id"])

    return {
        "bank": account("HDFC", "assets.cash", balance="500"),
        "other": account("ICICI", "assets.cash"),
        "fund": account("Fund", "assets.investment"),
        "loan": account("Car", "liabilities.loan"),
        "card": account("Visa", "liabilities.cards"),
        "food": UUID(category(client, "Food")["id"]),
    }


def line(place: UUID, side: PostingSide, amount: str) -> PostingCreate:
    return PostingCreate(account_id=place, side=side, amount=Decimal(amount))


def entry(*lines: PostingCreate, **extra) -> TransactionCreate:
    return TransactionCreate(date=DAY, postings=list(lines), **extra)


# ---- accounts ----------------------------------------------------------------------------------------------------


def test_a_currency_nobody_knows_stops_everything(svc, monkeypatch):
    monkeypatch.setattr(svc.accounts.pr, "currency", lambda: "XXQ")
    monkeypatch.setattr(svc.transactions.pr, "currency", lambda: "XXQ")
    for service in (svc.accounts, svc.transactions):
        with pytest.raises(RuntimeError, match="does not know"):
            service.currency()


def test_two_first_requests_at_once_make_the_types_once(session, monkeypatch):
    svc = services(session, uuid4())
    svc.accounts.ensure_roots()
    kept = [a for a in svc.accounts.ar.list() if a.system_key != "assets.cash"]
    there, asked = svc.accounts.ar.list, []

    def before_the_other_request_ended():
        asked.append(1)
        return kept if len(asked) == 1 else there()

    monkeypatch.setattr(svc.accounts.ar, "list", before_the_other_request_ended)
    monkeypatch.setattr(session, "commit", lambda: (_ for _ in ()).throw(IntegrityError("insert", {}, Exception())))
    found = svc.accounts.ensure_roots()
    assert [a.system_key for a in found].count("assets.cash") == 1


def test_a_root_is_found_even_in_accounts_that_make_no_sense():
    one, two = Account(id=uuid4(), name="One"), Account(id=uuid4(), name="Two")
    one.parent_id, two.parent_id = two.id, one.id
    assert AccountService.root_name(one, {one.id: one, two.id: two}) == "One", "a circle ends where it began"
    two.parent_id = GONE
    assert AccountService.root_name(two, {two.id: two}) == "Two", "a parent that is not there"


def test_only_accounts_of_one_type_that_are_open_are_merged(client, svc, places, monkeypatch):
    with pytest.raises(ValueError, match="same type"):
        svc.accounts.merge(places["other"], places["fund"])
    with monkeypatch.context() as patch:
        patch.setattr(svc.accounts.tr, "repoint_account", broken)
        with pytest.raises(RuntimeError):
            svc.accounts.merge(places["bank"], places["other"])
    assert svc.accounts.read(places["bank"]).balance == 500
    svc.accounts.close(places["other"])
    with pytest.raises(ValueError, match="'ICICI' is closed"):
        svc.accounts.merge(places["bank"], places["other"])


def test_a_type_that_is_closed_takes_no_accounts(session, svc, places):
    parent = svc.accounts.type_parent(svc.accounts.ar.list(), "assets.cash")
    svc.accounts.ar.set_closed([parent.id], DAY)
    with pytest.raises(ValueError, match="'Cash' is closed"):
        svc.accounts.create(AccountCreate(name="Axis", type="assets.cash"))
    session.rollback()


def test_an_account_is_made_with_what_comes_after_it(session, svc):
    made = svc.accounts.create(AccountCreate(name="Axis", type="assets.cash"), commit=False)
    session.rollback()
    assert svc.accounts.read(made.id) is None


def test_a_root_can_be_called_what_it_is_called(svc, root_accounts):
    assert svc.accounts.update(UUID(root_accounts["Assets"]), AccountUpdate(name="Assets")).name == "Assets"


def test_an_account_that_cannot_be_changed_or_removed_stays(session, svc, places, monkeypatch):
    bank = places["bank"]
    assert svc.accounts.update(bank, AccountUpdate()).name == "HDFC", "nothing named, nothing changed"
    with pytest.raises(ValueError, match="decimal places"):
        svc.accounts.update(bank, AccountUpdate(name="Renamed", balance=Decimal("1.234")))
    assert svc.accounts.read(bank).name == "HDFC"
    with monkeypatch.context() as patch:
        patch.setattr(svc.accounts.ar, "update", lambda *a: None)
        with pytest.raises(RuntimeError, match="failed to update"):
            svc.accounts.update(bank, AccountUpdate(name="New"))
    with monkeypatch.context() as patch:
        patch.setattr(svc.accounts.ar, "delete", lambda *a: None)
        with pytest.raises(ValueError, match="not found"):
            svc.accounts.delete(places["other"])
    svc.accounts.ar.create(AccountBase(name="Inside", parent_id=places["other"], type="assets.cash"))
    with pytest.raises(AccountInUseError, match="sub-accounts"):
        svc.accounts.delete(places["other"])
    with pytest.raises(ValueError, match="group of accounts"):
        svc.transactions.create(entry(line(places["other"], DEBIT, "5"), line(places["bank"], CREDIT, "5")))
    session.rollback()


def test_what_is_not_there_has_no_page(svc, places):
    with pytest.raises(ValueError, match="account not found"):
        svc.accounts._read(GONE)
    assert svc.accounts.bill_and_cycle(GONE, DAY) is None
    assert svc.accounts.bill_and_cycle(places["card"], DAY) is None, "a card with no bill days"
    assert svc.accounts.register_page(GONE, DAY) is None


def test_a_register_names_each_other_account_once(svc, places):
    svc.transactions.create(
        entry(line(places["bank"], CREDIT, "10"), line(places["other"], DEBIT, "6"), line(places["other"], DEBIT, "4"))
    )
    whole = [e.counter_accounts for e in svc.accounts.register(places["bank"]) if e.date == DAY]
    page = svc.accounts.register_page(places["bank"], date(2026, 12, 31))
    assert whole == [["ICICI"]] == [e.counter_accounts for e in page.entries if e.date == DAY]


# ---- entries -----------------------------------------------------------------------------------------------------


def test_an_entry_that_does_not_balance_is_refused(svc, places):
    lines = [line(places["bank"], CREDIT, "10"), line(places["other"], DEBIT, "10")]
    lines[0].amount = Decimal(9)
    with pytest.raises(ValueError, match="must balance"):
        svc.transactions.create(TransactionCreate.model_construct(date=DAY, postings=lines, tags=[], envelopes=[]))


def test_an_import_has_no_limit_a_day(session, places, monkeypatch):
    monkeypatch.setattr(settings, "max_transactions_per_day", 1)
    svc = services(session, origin="import")
    moves = [entry(line(places["bank"], CREDIT, "1"), line(places["other"], DEBIT, "1")) for _ in range(3)]
    assert svc.transactions.record_batch(moves[:2]).created == 2
    assert svc.transactions.create(moves[2]).created_via == "import"


def test_a_kind_nobody_knows_is_refused(svc):
    with pytest.raises(ValueError, match="must be expense, income or transfer"):
        svc.transactions.list(kind="gift")


def test_a_payee_paid_from_a_closed_account_is_not_offered(svc, places):
    svc.transactions.create(entry(line(places["bank"], CREDIT, "5"), line(places["other"], DEBIT, "5"), payee="Asha"))
    assert [r.payee for r in svc.transactions.payee_routes()] == ["Asha"]
    svc.transactions.create(entry(line(places["other"], CREDIT, "5"), line(places["bank"], DEBIT, "5")))
    svc.accounts.close(places["other"])
    assert svc.transactions.payee_routes() == []


def test_an_entry_that_goes_away_while_it_is_changed(svc, places, monkeypatch):
    made = svc.transactions.create(entry(line(places["bank"], CREDIT, "5"), line(places["other"], DEBIT, "5")))
    monkeypatch.setattr(svc.transactions.tr, "update", lambda *a: None)
    with pytest.raises(RuntimeError, match="failed to update"):
        svc.transactions.update(made.id, TransactionUpdate(payee="x"))


# ---- checking the books ------------------------------------------------------------------------------------------


def test_books_that_are_not_sound_are_told_of(svc, places, root_accounts, monkeypatch):
    """The database refuses each of these, so they are put before the check as if it had not."""
    made = svc.transactions.create(entry(line(places["bank"], CREDIT, "5"), line(places["other"], DEBIT, "5")))

    def said(*lines: tuple[UUID, PostingSide, str]) -> str:
        rows = [SimpleNamespace(transaction_id=made.id, account_id=a, side=s, amount=Decimal(n)) for a, s, n in lines]
        monkeypatch.setattr(svc.reports.tr, "all_postings", lambda: rows)
        found = svc.reports.trial_balance()
        assert not found.balanced
        return " ".join(p for p in found.problems if str(made.id) in p)

    bank, assets = places["bank"], UUID(root_accounts["Assets"])
    assert "does not exist or is not yours" in said((GONE, DEBIT, "5"), (bank, CREDIT, "5"))
    assert "posts to the root account 'Assets'" in said((assets, DEBIT, "5"), (bank, CREDIT, "5"))
    assert "a posting that is not positive" in said((bank, DEBIT, "0"), (bank, CREDIT, "0"))
    assert "does not balance" in said((bank, DEBIT, "5"), (places["other"], CREDIT, "4"))
    assert "has 1 posting," in said((bank, DEBIT, "5"))


# ---- helpers -----------------------------------------------------------------------------------------------------


def test_a_category_goes_on_the_line_outside_the_budget(svc, places):
    accounts = {a.id: a for a in svc.accounts.ar.list()}
    for outside, marked in ((places["loan"], 1), (places["other"], 0)):
        lines = [line(places["bank"], CREDIT, "5"), line(outside, DEBIT, "5")]
        label_simple(accounts, lines, places["food"])
        assert [p.category_id for p in lines] == [places["food"] if n == marked else None for n in (0, 1)]


def test_a_salary_into_the_bank_and_a_fund_counts_for_what_reached_the_bank(svc, places, root_accounts):
    """An older file's entry: its income is scaled to the part that crossed the budget's edge."""
    accounts = {a.id: a for a in svc.accounts.ar.list()}
    income, expenses = UUID(root_accounts["Income"]), UUID(root_accounts["Expenses"])
    salary, nothing = uuid4(), uuid4()

    def row(t: UUID, place: UUID, side: PostingSide, amount: str) -> SimpleNamespace:
        return SimpleNamespace(transaction_id=t, account_id=place, side=side, amount=Decimal(amount))

    rows = [
        row(salary, places["bank"], DEBIT, "75"),
        row(salary, places["fund"], DEBIT, "25"),
        row(salary, income, CREDIT, "60"),
        row(salary, income, CREDIT, "40"),
        # As much spent as earned: nothing to scale.
        row(nothing, places["bank"], DEBIT, "5"),
        row(nothing, places["fund"], CREDIT, "5"),
        row(nothing, income, CREDIT, "5"),
        row(nothing, expenses, DEBIT, "5"),
    ]
    scaled, ignored = mixed_shares(rows, accounts, {places["bank"]}, {income, expenses}, 2)
    assert scaled == {2: Decimal("-45.00"), 3: Decimal("-30.00")}
    assert ignored == {1, 5}
    assert spends_from_categories(rows, list(accounts.values()), {}, None, 2) == {}


def test_a_line_with_no_category_reads_as_its_root():
    income = uuid4()
    index = AccountIndex({income: "Income"}, {income: "Income"})
    assert index.category_name(income, None) == "Income"
    assert index.category_name(uuid4(), None) == "Uncategorised"
    assert (origin_label(None), origin_label("import")) == (None, "an import")
