"""A card's page, one billing cycle at a time (the owner's choice, 2026-11-29: option B of
https://claude.ai/artifact/VKbdjzT6et5mrf7xavV4Nt). A cycle runs from the day after one statement to the next statement
day and is named by that statement date; an entry belongs to the cycle the card posts it in (its line's posting date,
else its own date), as the bill counts it."""

import uuid
from datetime import date, timedelta

import pytest

from finode.clock import local_today
from finode.services.ledger import cards
from finode.services.pages.accounts_view import account_page
from tests.books import leg, post_account
from tests.svc import services

TODAY = date(2026, 11, 29)


def test_a_day_belongs_to_the_cycle_that_closes_on_the_next_statement_day():
    assert cards.cycle_end(15, date(2026, 11, 29)) == date(2026, 12, 15)
    assert cards.cycle_end(15, date(2026, 11, 15)) == date(2026, 11, 15), "the statement day closes its own cycle"
    assert cards.cycle_end(15, date(2026, 11, 16)) == date(2026, 12, 15)
    assert cards.cycle_end(31, date(2026, 2, 10)) == date(2026, 2, 28), "day 31 in a short month"


def test_a_cycle_starts_the_day_after_the_statement_before():
    assert cards.cycle_start(15, date(2026, 12, 15)) == date(2026, 11, 16)
    assert cards.cycle_start(15, date(2026, 1, 15)) == date(2025, 12, 16), "across a year"
    assert cards.cycle_start(31, date(2026, 3, 31)) == date(2026, 3, 1)
    assert cards.cycle_start(31, date(2026, 2, 28)) == date(2026, 2, 1)


@pytest.fixture
def card(client, root_accounts):
    return post_account(
        client, {"name": "Regalia", "parent_id": root_accounts["Liabilities"], "statement_day": 15, "due_day": 5}
    ).json()


def entry(client, debit, credit, amount, on, payee, posted_on=None):
    extra = {"posted_on": posted_on} if posted_on else {}
    lines = [leg(debit, "debit", amount, **(extra if debit.get("statement_day") else {}))]
    lines.append(leg(credit, "credit", amount, **(extra if credit.get("statement_day") else {})))
    made = client.post("/api/transactions/", json={"date": on, "payee": payee, "postings": lines})
    assert made.status_code == 201, made.text


@pytest.fixture
def history(client, card, account, expense_account):
    """Spending and payments on the card across three cycles, one line posted in the cycle after its date, and one
    entry dated ahead."""
    spend = [
        ("2026-10-01", "1000", "Opening shop", None),
        ("2026-10-19", "3400", "Myntra", None),
        ("2026-11-02", "2780", "Shell", None),
        ("2026-11-15", "6200", "Croma", None),  # the statement day: on the statement
        ("2026-11-14", "500", "Late post", "2026-11-16"),  # dated in the old cycle, posted in the new one
        ("2026-11-18", "1121", "BigBasket", None),
        ("2026-12-02", "900", "Ahead", None),
    ]
    for on, amount, payee, posted in spend:
        entry(client, expense_account, card, amount, on, payee, posted)
    entry(client, card, account, "9000", "2026-10-24", "Paid in October")
    entry(client, card, account, "3000", "2026-11-20", "Paid in November")
    return card


def page_of(session, card, cycle=None):
    return account_page(services(session).accounts, uuid.UUID(card["id"]), TODAY, cycle=cycle)


def payees(page):
    return [e.title for e in page.entries]


def test_the_page_opens_on_this_cycle_with_only_its_entries(session, history):
    page = page_of(session, history)
    cycle = page.cycle
    assert cycle is not None
    assert (cycle.start, cycle.end, cycle.current, cycle.latest_statement) == (
        date(2026, 11, 16),
        date(2026, 12, 15),
        True,
        False,
    )
    assert str(cycle.spent) == "1621.00" and str(cycle.paid) == "3000.00", "the late line counts where it posts"
    assert cycle.statement_balance is None and cycle.due_date is None, "this cycle's statement is still to come"
    assert (cycle.previous, cycle.next) == (date(2026, 11, 15), None)
    assert payees(page) == ["Paid in November", "BigBasket", "Late post"]
    assert [u.title for u in page.upcoming] == ["Ahead"], "what is dated ahead waits in this cycle"
    assert page.bill is not None and str(page.bill.bill) == "1380.00", "the bill is still the last statement's"


def test_the_last_cycle_is_its_statement(session, history):
    page = page_of(session, history, date(2026, 11, 15))
    cycle = page.cycle
    assert cycle is not None
    assert (cycle.start, cycle.end, cycle.current, cycle.latest_statement) == (
        date(2026, 10, 16),
        date(2026, 11, 15),
        False,
        True,
    )
    assert str(cycle.spent) == "12380.00" and str(cycle.paid) == "9000.00"
    assert str(cycle.statement_balance) == "4380.00", "owed when the statement closed"
    assert cycle.due_date == date(2026, 12, 5)
    assert (cycle.previous, cycle.next) == (date(2026, 10, 15), date(2026, 12, 15))
    assert payees(page) == ["Croma", "Shell", "Paid in October", "Myntra"]
    assert page.upcoming == [], "what is dated ahead is not part of a closed cycle"


def test_any_day_names_the_cycle_it_falls_in_and_nothing_lies_ahead_of_this_one(session, history):
    assert page_of(session, history, date(2026, 11, 3)).cycle.end == date(2026, 11, 15)
    assert page_of(session, history, date(2027, 3, 15)).cycle.end == date(2026, 12, 15), "a cycle to come: this one"


def test_on_a_statement_day_that_statement_is_closed_and_this_cycle_is_the_next(session, history):
    page = account_page(services(session).accounts, uuid.UUID(history["id"]), date(2026, 11, 15))
    assert page.cycle is not None and page.bill is not None
    assert (page.cycle.start, page.cycle.end, page.cycle.current) == (date(2026, 11, 16), date(2026, 12, 15), True)
    assert page.bill.statement_date == date(2026, 11, 15), "the same statement the bill is for"


def test_the_first_cycle_has_nothing_before_it(session, history):
    cycle = page_of(session, history, date(2026, 10, 15)).cycle
    assert (cycle.start, cycle.end, cycle.previous) == (date(2026, 9, 16), date(2026, 10, 15), None)
    assert cycle.latest_statement is False and str(cycle.statement_balance) == "1000.00"


def test_the_bills_bars_are_every_cycle_newest_first_with_its_statement(session, history):
    """Every cycle back to the card's first line, each with what was spent in it and what its statement billed, whichever
    cycle is open; and at least six (2026-12-29), the ones before the first line with nothing in them."""
    for opened in (None, date(2026, 10, 15)):
        cycles = page_of(session, history, opened).cycle.cycles
        assert [(c.start, c.end, c.current) for c in cycles] == [
            (date(2026, 11, 16), date(2026, 12, 15), True),
            (date(2026, 10, 16), date(2026, 11, 15), False),
            (date(2026, 9, 16), date(2026, 10, 15), False),
            (date(2026, 8, 16), date(2026, 9, 15), False),
            (date(2026, 7, 16), date(2026, 8, 15), False),
            (date(2026, 6, 16), date(2026, 7, 15), False),
        ]
        assert [str(c.spent) for c in cycles] == ["1621.00", "12380.00", "1000.00", "0.00", "0.00", "0.00"]
        assert [c.statement_balance if c.current else str(c.statement_balance) for c in cycles] == [
            None,
            "4380.00",
            "1000.00",
            "0.00",
            "0.00",
            "0.00",
        ]


def test_an_account_without_bill_days_has_no_cycles(client, session, root_accounts, account, expense_account):
    plain = post_account(client, {"name": "Axis", "parent_id": root_accounts["Liabilities"]}).json()
    entry(client, expense_account, plain, "100", "2026-11-01", "Shop")
    page = account_page(services(session).accounts, uuid.UUID(plain["id"]), TODAY, cycle=date(2026, 11, 15))
    assert page.cycle is None and payees(page) == ["Shop"]


def test_the_route_takes_a_cycle_and_opens_on_this_one_by_default(client, root_accounts, account, expense_account):
    today = local_today()
    # On its statement day a card's page already opens on the next cycle (that day's statement is closed), while an
    # entry made that day still falls in the closed one: keep today off the statement day so the test means the same
    # every day of the month.
    day = 15 if today.day != 15 else 20
    card = post_account(
        client, {"name": "Regalia", "parent_id": root_accounts["Liabilities"], "statement_day": day, "due_day": 5}
    ).json()
    this_end = cards.cycle_end(day, today)
    last_end = cards.cycle_end(day, cards.cycle_start(day, this_end) - timedelta(days=1))
    entry(client, expense_account, card, "250", cards.cycle_start(day, last_end).isoformat(), "Older")
    entry(client, expense_account, card, "75", today.isoformat(), "Today")
    view = client.get(f"/api/views/accounts/{card['id']}").json()
    assert view["cycle"]["end"] == this_end.isoformat() and view["cycle"]["current"] is True
    assert [e["title"] for e in view["entries"]] == ["Today"]
    last = client.get(f"/api/views/accounts/{card['id']}", params={"cycle": last_end.isoformat()}).json()
    assert last["cycle"]["end"] == last_end.isoformat() and [e["title"] for e in last["entries"]] == ["Older"]
    assert last["cycle"]["statement_balance"] == "250.00"
    junk = client.get(f"/api/views/accounts/{card['id']}", params={"cycle": "soon"})
    assert junk.status_code == 200 and junk.json()["cycle"]["end"] == this_end.isoformat(), "anything else: this one"


def test_an_ordinary_accounts_page_has_no_cycle(client, account):
    assert client.get(f"/api/views/accounts/{account['id']}").json()["cycle"] is None
