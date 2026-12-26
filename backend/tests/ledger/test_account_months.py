"""An account's page, one month at a time (the owner's choice, 2026-11-29, and for every account that shows no billing
cycle since 2026-12-25). The hero's month picker chooses the month; the hero shows
the balance at its end (today for this month), what it started at, and the money that came in and went out; the list
shows only that month's entries, by their own date."""

import uuid
from datetime import date

import pytest

from finode.clock import local_today
from finode.services.pages.accounts_view import account_page
from tests.books import leg, post_account
from tests.svc import services

TODAY = date(2026, 11, 29)


def entry(client, debit, credit, amount, on, payee, **line):
    made = client.post(
        "/api/transactions/",
        json={
            "date": on,
            "payee": payee,
            "postings": [leg(debit, "debit", amount, **line), leg(credit, "credit", amount)],
        },
    )
    assert made.status_code == 201, made.text


@pytest.fixture
def history(client, account, expense_account, income_account):
    """Checking across three months, a transfer to another account of the person's, a line posted a few days after its
    date, and an entry dated ahead."""
    wallet = post_account(client, {"name": "Paytm", "type": "assets.cash"}).json()
    entry(client, account, income_account, "1000", "2026-09-15", "September pay")
    entry(client, account, income_account, "500", "2026-10-05", "October pay")
    entry(client, expense_account, account, "200", "2026-10-20", "Groceries")
    entry(client, expense_account, account, "30", "2026-10-31", "Late post", posted_on="2026-11-02")
    entry(client, expense_account, account, "300", "2026-11-03", "Rent")
    entry(client, wallet, account, "100", "2026-11-10", "Top up")
    entry(client, account, income_account, "50", "2026-11-25", "Refund")
    entry(client, expense_account, account, "70", "2026-12-02", "Ahead")
    return account


def page_of(session, account, month=None):
    return account_page(services(session).accounts, uuid.UUID(account["id"]), TODAY, month=month)


def titles(page):
    return [e.title for e in page.entries]


def test_the_page_opens_on_this_month(session, history):
    page = page_of(session, history)
    month = page.month
    assert month is not None and page.cycle is None
    assert (month.month, month.current, month.next) == ("2026-11", True, None)
    assert str(month.opening) == "1270.00", "what October left"
    assert str(month.money_in) == "50.00" and str(month.money_out) == "400.00", "a transfer out is money out"
    assert str(month.closing) == "920.00"
    assert titles(page) == ["Refund", "Top up", "Rent"]
    assert [u.title for u in page.upcoming] == ["Ahead"], "what is dated ahead waits in this month"


def test_a_past_month_is_its_own_entries_and_where_it_ended(session, history):
    page = page_of(session, history, date(2026, 10, 1))
    month = page.month
    assert month is not None
    assert (month.month, month.current, month.next) == ("2026-10", False, "2026-11")
    assert (str(month.opening), str(month.money_in), str(month.money_out), str(month.closing)) == (
        "1000.00",
        "500.00",
        "230.00",
        "1270.00",
    )
    assert titles(page) == ["Late post", "Groceries", "October pay"], "an account lists a line by its entry's date"
    assert page.upcoming == []


def test_a_month_with_nothing_starts_and_ends_where_it_was(session, history):
    month = page_of(session, history, date(2026, 8, 1)).month
    assert month is not None
    assert (str(month.opening), str(month.money_in), str(month.money_out), str(month.closing)) == (
        "0.00",
        "0.00",
        "0.00",
        "0.00",
    )


def test_every_account_without_a_billing_cycle_has_months(client, session, root_accounts):
    services_ = services(session).accounts
    made = {
        kind: post_account(client, {"name": f"My {kind}", "type": kind, **more}).json()
        for kind, more in {
            "assets.cash": {},
            "assets.investment": {},
            "liabilities.loan": {},
            "liabilities.cards": {},
        }.items()
    }
    for kind, one in made.items():
        month = account_page(services_, uuid.UUID(one["id"]), TODAY).month
        assert month is not None and month.owed == kind.startswith("liabilities."), kind
    with_days = post_account(
        client, {"name": "Visa", "type": "liabilities.cards", "statement_day": 15, "due_day": 5}
    ).json()
    page = account_page(services_, uuid.UUID(with_days["id"]), TODAY)
    assert page.month is None and page.cycle is not None, "a card with its bill days shows its cycle"
    assert account_page(services_, uuid.UUID(root_accounts["Assets"]), TODAY).month is None, "a group's page"


def test_a_loans_month_says_what_was_added_and_what_was_repaid(client, session, account, expense_account):
    loan = post_account(client, {"name": "Car loan", "type": "liabilities.loan"}).json()
    entry(client, account, loan, "1000", "2026-10-02", "Borrowed")
    entry(client, expense_account, loan, "10", "2026-11-05", "Interest")
    entry(client, loan, account, "110", "2026-11-10", "EMI")
    page = page_of(session, loan)
    month = page.month
    assert month is not None and month.owed and page.total == 2
    assert (str(month.opening), str(month.money_in), str(month.money_out), str(month.closing)) == (
        "1000.00",
        "10.00",
        "110.00",
        "900.00",
    )
    assert titles(page) == ["EMI", "Interest"]


def test_the_route_takes_a_month_and_opens_on_this_one(client, account, expense_account):
    today = local_today()
    this = today.strftime("%Y-%m")
    earlier = date(today.year - 1, today.month, 1)
    entry(client, expense_account, account, "40", today.isoformat(), "Today")
    entry(client, expense_account, account, "25", earlier.isoformat(), "Last year")
    view = client.get(f"/api/views/accounts/{account['id']}").json()
    assert view["total"] == 1 and view["month"]["month"] == this and [e["title"] for e in view["entries"]] == ["Today"]
    old = client.get(f"/api/views/accounts/{account['id']}", params={"month": earlier.strftime("%Y-%m")}).json()
    assert [e["title"] for e in old["entries"]] == ["Last year"] and old["month"]["money_out"] == "25.00"
    for junk in ("soon", "2999-01"):
        got = client.get(f"/api/views/accounts/{account['id']}", params={"month": junk}).json()
        assert got["month"]["month"] == this, f"{junk}: this month"
