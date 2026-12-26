"""How a row of a list names itself (services/pages/transaction_rows.py): the same on every list of the app."""

from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from finode.schemas.account import RegisterEntry
from finode.services.pages.transaction_rows import AccountIndex, account_register_row, category_register_row, to_row
from tests.books import category, leg, post_account
from tests.svc import services


def entry(client, *, payee=None, comment=None, postings):
    response = client.post("/api/transactions/", json={"payee": payee, "comment": comment, "postings": postings})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def row_of(session, transaction_id):
    svc = services(session)
    index = AccountIndex.build(svc.accounts.list(), svc.categories.list(include_closed=True))
    return to_row(svc.transactions.read(UUID(transaction_id)), index)


def words(row):
    """A row's second line as plain text."""
    return "".join(p.joint + p.text for p in row.line)


def test_a_row_names_itself_as_the_list_does(client, session, root_accounts):
    card = post_account(client, {"name": "Card", "parent_id": root_accounts["Liabilities"]}).json()
    bank = post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"], "balance": "500"}).json()
    food = category(client, "Food")

    paid = entry(client, payee="Swiggy", postings=[leg(food, "debit", "30"), leg(card, "credit", "30")])
    plain = entry(client, postings=[leg(food, "debit", "10"), leg(card, "credit", "10")])
    noted = entry(client, payee="Cafe", comment="lunch", postings=[leg(food, "debit", "5"), leg(bank, "credit", "5")])

    swiggy = row_of(session, paid)
    assert (swiggy.title, words(swiggy), swiggy.kind, swiggy.is_system) == ("Swiggy", "", "expense", False)
    unnamed = row_of(session, plain)
    assert (unnamed.title, words(unnamed)) == ("Food", ""), "the icon shows the category, the entry the account"
    assert words(row_of(session, noted)) == "lunch"

    opening = next(
        t for t in client.get("/api/transactions/").json() if t["payee"] == "Opening balance" and t["comment"]
    )
    opened = row_of(session, opening["id"])
    assert opened.is_system and words(opened) == "Bank", "the system account and the stock note say nothing"


def _entry(**given):
    base = {
        "transaction_id": uuid4(),
        "date": date(2026, 12, 13),
        "payee": "Card payment",
        "comment": None,
        "counter_accounts": ["ICICI Card"],
        "change": Decimal("-100"),
        "balance": Decimal("0"),
    }
    return RegisterEntry(**{**base, **given})


def test_an_account_page_row_names_only_what_its_icon_and_page_do_not():
    """Day cards (2026-12-13): a category is the icon's to show; a move names where it went, then the note."""
    assert account_register_row(_entry(), "Assets").sub == "To ICICI Card"
    assert account_register_row(_entry(change=Decimal("100")), "Assets").sub == "From ICICI Card"
    spent = _entry(payee="Swiggy", counter_accounts=["Food"], categorised=True, comment="lunch")
    assert account_register_row(spent, "Assets").sub == "lunch"
    assert account_register_row(_entry(payee=None), "Assets").sub == "", "the title already names the other account"


def test_a_category_page_row_keeps_only_the_note():
    assert category_register_row(_entry(payee="Swiggy", counter_accounts=["HDFC"]), earning=False).sub == ""
    noted = _entry(payee="Swiggy", counter_accounts=["HDFC"], comment="lunch")
    assert category_register_row(noted, earning=False).sub == "lunch"


def test_an_opening_balance_on_its_account_says_no_route():
    opening = _entry(payee="Opening balance", counter_accounts=["Opening Balances"], change=Decimal("100"))
    assert account_register_row(opening, "Assets").sub == ""


def test_the_account_page_reads_the_category_from_the_icon(client, session, root_accounts):
    bank = post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"]}).json()
    food = category(client, "Food")
    entry(client, payee="Swiggy", postings=[leg(food, "debit", "30"), leg(bank, "credit", "30")])
    page = services(session).accounts.register_page(UUID(bank["id"]), date(2999, 1, 1))
    assert page is not None
    assert [account_register_row(e, "Assets").sub for e in page.entries if e.payee == "Swiggy"] == [""]
