"""The accounts the Add screen offers in one tap (services/entries/usual_accounts.py): the ones the person usually picks
for that kind of entry."""

from datetime import timedelta

import pytest

from finode.clock import local_today
from finode.services.entries.usual_accounts import USUAL_DAYS
from tests.books import category, leg, post_account
from tests.guards.test_isolation import B_USER, signed_in_as

TODAY = local_today()


@pytest.fixture
def own(client, root_accounts):
    """Accounts of each type and a category of each kind, by name."""

    def account(name, type):
        return post_account(client, {"name": name, "type": type}).json()

    return {
        "Axis": account("Axis", "assets.cash"),
        "Bank": account("Bank", "assets.cash"),
        "Cash": account("Cash", "assets.cash"),
        "Visa": account("Visa", "liabilities.cards"),
        "Fund": account("Fund", "assets.investment"),
        "Food": category(client, "Food"),
        "Pay": category(client, "Pay", kind="income"),
        "Expenses": {"id": root_accounts["Expenses"]},
    }


@pytest.fixture
def record(client, own):
    def save(*lines, on=TODAY):
        postings = [leg(own[name], side, amount) for name, side, amount in lines]
        saved = client.post("/api/transactions/", json={"date": on.isoformat(), "postings": postings})
        assert saved.status_code == 201, saved.text
        return saved.json()

    return save


@pytest.fixture
def usual(client, own):
    def read(**asked):
        names = {o["id"]: name for name, o in own.items()}
        seen = client.get("/api/views/entry-form", params=asked)
        assert seen.status_code == 200, seen.text
        return {did: [names[i] for i in ids] for did, ids in seen.json()["usual_accounts"].items()}

    return read


def spend(source, to="Food"):
    return (to, "debit", "10"), (source, "credit", "10")


def test_before_the_first_entry_the_budgets_accounts_are_offered_as_the_picker_lists_them(usual):
    start = ["Axis", "Bank", "Cash", "Visa"]
    assert usual() == {"expense": start, "income": start, "transfer_from": start, "transfer_to": start}


def test_nobody_with_no_account_is_offered_one(client, root_accounts):
    offered = client.get("/api/views/entry-form").json()["usual_accounts"]
    assert offered == {"expense": [], "income": [], "transfer_from": [], "transfer_to": []}


def test_the_ones_used_most_come_first_for_each_kind_apart(usual, record):
    for _ in range(3):
        record(*spend("Visa"))
    record(*spend("Cash"))
    record(("Bank", "debit", "90"), ("Pay", "credit", "90"))
    record(("Fund", "debit", "20"), ("Bank", "credit", "20"))
    assert usual() == {
        "expense": ["Visa", "Cash", "Axis", "Bank"],
        "income": ["Bank", "Axis", "Cash", "Visa"],
        "transfer_from": ["Bank", "Axis", "Cash", "Visa"],
        "transfer_to": ["Fund", "Axis", "Bank", "Cash"],
    }


def test_of_two_used_as_often_the_one_used_last_comes_first(usual, record):
    record(*spend("Axis"), on=TODAY - timedelta(days=5))
    record(*spend("Cash"), on=TODAY - timedelta(days=2))
    record(*spend("Bank"), on=TODAY - timedelta(days=5))
    assert usual()["expense"] == ["Cash", "Axis", "Bank", "Visa"]


def test_only_the_last_three_months_count_and_nothing_dated_ahead(usual, record):
    record(*spend("Visa"), on=TODAY - timedelta(days=USUAL_DAYS + 1))
    record(*spend("Bank"), on=TODAY + timedelta(days=1))
    record(*spend("Cash"), on=TODAY - timedelta(days=USUAL_DAYS))
    assert usual()["expense"] == ["Cash", "Axis", "Bank", "Visa"]


def test_a_line_waiting_for_its_category_is_spending_too(usual, record):
    record(*spend("Visa", to="Expenses"))
    assert usual()["expense"][0] == "Visa"


def test_an_entry_that_is_more_than_one_thing_counts_each_line_for_what_it_did(usual, record):
    # A salary part bank, part fund; an EMI-like entry that is part spending; money given back by a shop.
    record(("Bank", "debit", "80"), ("Fund", "debit", "20"), ("Pay", "credit", "100"))
    record(("Food", "debit", "10"), ("Fund", "debit", "40"), ("Cash", "credit", "50"))
    record(("Axis", "debit", "15"), ("Food", "credit", "15"))
    assert usual() == {
        "expense": ["Cash", "Axis", "Bank", "Visa"],
        "income": ["Bank", "Fund", "Axis", "Cash"],
        "transfer_from": ["Axis", "Bank", "Cash", "Visa"],
        "transfer_to": ["Axis", "Bank", "Cash", "Visa"],
    }


def test_an_opening_balance_is_not_a_use(client, usual, own):
    own["Zed"] = post_account(client, {"name": "Zed", "type": "assets.cash", "balance": "500"}).json()
    assert usual()["transfer_to"] == ["Axis", "Bank", "Cash", "Zed"]


def test_a_closed_account_and_a_contacts_are_not_offered(client, usual, record, own):
    asha = client.post("/api/contacts/", json={"name": "Asha"}).json()
    lent = {"direction": "sent", "purpose": "loan", "amount": "5", "account_id": own["Bank"]["id"]}
    saved = client.post(f"/api/contacts/{asha['id']}/transfers", json={**lent, "date": TODAY.isoformat()})
    assert saved.status_code == 201, saved.text
    record(*spend("Cash"))
    record(("Cash", "debit", "10"), ("Axis", "credit", "10"), on=TODAY - timedelta(days=1))
    assert client.post(f"/api/accounts/{own['Cash']['id']}/close").status_code == 200
    offered = usual()
    assert offered["expense"] == ["Axis", "Bank", "Visa"]
    assert offered["transfer_from"] == ["Bank", "Axis", "Visa"], "lending from it is a use; the contact is no account"
    assert offered["transfer_to"] == ["Axis", "Bank", "Visa"]


def test_nobody_elses_entries_count(client, usual, record):
    record(*spend("Visa"))
    with signed_in_as(B_USER):
        mine = post_account(client, {"name": "Mine", "type": "assets.cash"}).json()
        assert client.get("/api/views/entry-form").json()["usual_accounts"]["expense"] == [mine["id"]]
    assert usual()["expense"][0] == "Visa"
