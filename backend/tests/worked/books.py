"""The books of the worked examples. Each writes through the API, so what is in them is what a person could have made.
To cover a rule better, add to one of these (or add one, and name it in BOOKS), then write the files again."""

import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from tests.books import category, fill, leg, new_envelope, split

type Books = dict[str, Any]


@dataclass(frozen=True)
class Example:
    about: str
    # The day the books were written on, then the days the pages are read on.
    written: date
    read: tuple[date, ...]
    write: Callable[..., None]
    # Fixtures the books start from.
    needs: tuple[str, ...] = ()


def ok(response) -> Any:
    assert response.status_code in (200, 201, 204), response.text
    return response.json() if response.content else None


def account(client, name: str, kind: str, **extra) -> Books:
    return ok(client.post("/api/accounts/", json={"name": name, "type": kind, **extra}))


def entry(client, day: str, amount: str, to: Books, source: Books, **extra) -> Books:
    """One amount from one place to another; `posted_on` is the day the account it left posted it."""
    posted = {"posted_on": day_} if (day_ := extra.pop("posted_on", None)) else {}
    lines = [leg(to, "debit", amount), leg(source, "credit", amount, **posted)]
    return ok(client.post("/api/transactions/", json={"date": day, "postings": lines, **extra}))


def nothing(client) -> None:
    """Someone who has just signed up."""
    ok(client.get("/api/accounts/"))


def cards(client) -> None:
    bank = account(client, "HDFC", "assets.cash", balance="200000")
    # A statement day some months do not have, and a due day in the month after.
    visa = account(client, "Visa", "liabilities.cards", statement_day=31, due_day=20)
    # Due in the same month as the statement; bills in whole rupees.
    amex = account(client, "Amex", "liabilities.cards", statement_day=10, due_day=28, bill_rounding="nearest")
    plain = account(client, "Store card", "liabilities.cards")
    unused = account(client, "Unused", "liabilities.cards", statement_day=5, due_day=25)
    ok(client.post(f"/api/accounts/{unused['id']}/close"))
    food, fuel = category(client, "Food"), category(client, "Fuel")
    kitchen = new_envelope(client, "Kitchen")
    fill(client, kitchen["id"], "5000", "2025-12-01")

    entry(client, "2025-11-30", "1200.50", food, visa, payee="On the statement day")
    entry(client, "2025-12-01", "300", food, visa, payee="The day after", envelopes=split((kitchen, "300")))
    entry(client, "2025-12-20", "1200.50", visa, bank, payee="Visa bill")
    entry(client, "2025-12-31", "4500", fuel, visa, payee="Year end")
    entry(client, "2025-12-31", "99.99", food, visa, payee="Posted a day late", posted_on="2026-01-01")
    entry(client, "2026-01-15", "250", visa, food, payee="Refund")
    entry(client, "2026-01-19", "4800", visa, bank, payee="Visa bill")
    entry(client, "2026-02-14", "2100", food, visa, payee="Valentine's", envelopes=split((kitchen, "2100")))
    entry(client, "2026-02-28", "640", fuel, visa, payee="Short month")
    entry(client, "2026-03-01", "75", food, visa, payee="New cycle")
    entry(client, "2026-04-05", "999", fuel, visa, payee="Dated ahead")
    # Paid more than was owed: the card owes the person.
    entry(client, "2026-01-08", "1499.49", food, amex, payee="Half up")
    entry(client, "2026-01-10", "0.01", food, amex, payee="To the paisa")
    entry(client, "2026-01-25", "2000", amex, bank, payee="Overpaid")
    entry(client, "2026-02-11", "120", fuel, amex, payee="After the statement")
    entry(client, "2026-02-02", "350", food, plain, payee="No bill days")


def household(client) -> None:
    """The ledger the backup tests use (every feature), with what it leaves out."""
    accounts = {a["name"]: a for a in ok(client.get("/api/accounts/"))}
    categories = {c["name"]: c for c in ok(client.get("/api/categories/", params={"include_closed": True}))}
    people = {p["name"]: p for p in ok(client.get("/api/contacts/", params={"include_archived": True}))}
    bank, loan, alice = accounts["HDFC"], accounts["Home Loan"], people["Alice"]
    order = ["liabilities.cards", "assets.cash", "liabilities.loan", "assets.investment"]
    ok(client.patch("/api/profile/", json={"account_type_order": order}))
    ok(client.patch(f"/api/accounts/{bank['id']}", json={"pinned": True}))
    # Interest: outside the budget, on no category, and on one.
    entry(client, "2026-09-07", "812.35", {"id": accounts["Expenses"]["id"]}, loan, payee="Interest")
    entry(client, "2026-09-08", "90", categories["EMI"], loan, payee="Late fee")
    # A salary that is part bank, part reserve: the budget counts only what reached the bank.
    lines = [
        leg(bank, "debit", "88000"),
        leg(accounts["Index fund"], "debit", "12000"),
        leg(categories["Salary"], "credit", "100000"),
    ]
    ok(client.post("/api/transactions/", json={"date": "2026-09-09", "payee": "Employer", "postings": lines}))
    entry(client, "2026-09-09", "60", {"id": accounts["Expenses"]["id"]}, bank, payee="Unsorted")
    # Nobody named: a list calls these by where the money went, and neither is sorted yet.
    entry(client, "2026-09-07", "35", {"id": accounts["Expenses"]["id"]}, bank)
    entry(client, "2026-09-06", "15.50", bank, {"id": accounts["Income"]["id"]}, comment="found it")
    entry(client, "2026-09-25", "15000", loan, bank, payee="EMI", comment="next one")
    entry(client, "2026-10-02", "450", categories["Groceries"], accounts["Visa"], payee="DMart")

    carol = ok(client.post("/api/contacts/", json={"name": "Carol"}))
    opening = {"direction": "payable", "amount": "750", "date": "2026-08-20", "description": "Concert"}
    ok(client.post(f"/api/contacts/{carol['id']}/opening-balance", json=opening))
    let_off = {"direction": "payable", "amount": "250", "date": "2026-09-06"}
    ok(client.post(f"/api/contacts/{carol['id']}/forgive", json=let_off))
    large = {"direction": "sent", "purpose": "loan", "amount": "20000", "account_id": bank["id"], "date": "2026-09-05"}
    ok(client.post(f"/api/contacts/{alice['id']}/transfers", json={**large, "outside": True}))
    # Owed the same both ways, in the budget and outside it; and someone put away.
    even = ok(client.post("/api/contacts/", json={"name": "Esha"}))
    for owed in ({"direction": "receivable"}, {"direction": "payable", "outside": True}):
        opening = {**owed, "amount": "123456.50", "date": "2026-08-21"}
        ok(client.post(f"/api/contacts/{even['id']}/opening-balance", json=opening))
    away = ok(client.post("/api/contacts/", json={"name": "Dev", "phone": "98"}))
    ok(client.post(f"/api/contacts/{away['id']}/archive"))


def many(client) -> None:
    """Half a year of ordinary entries, in no particular order: more than a page of them, and days that hold several."""
    rng = random.Random(7)
    places = [account(client, name, "assets.cash", balance="60000") for name in ("Axis", "Cash", "Wallet")]
    places.append(account(client, "Card", "liabilities.cards", statement_day=15, due_day=5))
    spent = [category(client, name) for name in ("Eating out", "Groceries", "Rent", "Travel")]
    pay = category(client, "Pay", kind="income")
    envelopes = [new_envelope(client, name) for name in ("Home", "Fun", "Trips")]
    for month in range(1, 7):
        for envelope in envelopes:
            fill(client, envelope["id"], rng.randint(1, 60) * 100, f"2026-{month:02d}-01")
        entry(client, f"2026-{month:02d}-01", "75000", places[0], pay, payee="Employer")
    for _ in range(105):
        amount = f"{rng.randint(1, 3000)}.{rng.choice(['00', '50', '25', '99'])}"
        day = f"2026-{rng.randint(1, 6):02d}-{rng.choice([1, 2, 3, 14, 15, 16, 27, 28])}"
        day = date(*map(int, day.split("-"))).isoformat()
        kind = rng.random()
        if kind < 0.8:
            into = split((rng.choice(envelopes), amount)) if rng.random() < 0.7 else []
            payee = rng.choice(["Swiggy", "DMart", "Uber", "Landlord", None])
            tags = rng.sample(["trip", "work", "home"], rng.choice([0, 0, 1, 2]))
            entry(client, day, amount, rng.choice(spent), rng.choice(places), payee=payee, tags=tags, envelopes=into)
        else:
            to, source = rng.sample(places, 2)
            entry(client, day, amount, to, source)


BOOKS = {
    "new-person": Example("Someone who has just signed up", date(2026, 3, 5), (date(2026, 3, 5),), nothing),
    "cards": Example(
        "Credit cards: statement days some months lack, late posting, refunds, overpaying, entries dated ahead",
        date(2026, 3, 10),
        (date(2026, 2, 28), date(2026, 3, 1), date(2026, 3, 31), date(2026, 4, 25)),
        cards,
    ),
    "household": Example(
        "Every feature: people, shared bills and income, envelopes, loans, reserves, closed accounts, tags",
        date(2026, 9, 10),
        (date(2026, 9, 10), date(2026, 10, 1)),
        household,
        needs=("rich",),
    ),
    "many": Example("Six months of entries, more than a page of them", date(2026, 6, 20), (date(2026, 6, 20),), many),
}
