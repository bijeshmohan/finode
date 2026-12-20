"""An entry's expense or income split across categories from its page (2026-12-20, the owner's rule: zero or more
categories, each with an amount; the rest waits on the root). `GET`/`PUT /api/transactions/{transaction_id}/categories`."""

import pytest

from tests.books import category
from tests.svc import balanced


def _account(client, name, key, **extra):
    response = client.post("/api/accounts/", json={"name": name, "type": key, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def _row(choice, side, amount):
    return {"choice": choice, "side": side, "amount": amount, "category_id": None, "posted_on": None}


def _save(client, kind, payee, *rows):
    body = {"kind": kind, "date": "2026-01-10", "payee": payee, "comment": "", "tags": [], "rows": list(rows)}
    saved = client.post("/api/entries", json=body)
    assert saved.status_code == 201, saved.text
    return saved.json()["transaction_id"]


@pytest.fixture
def books(client):
    return {
        "bank": _account(client, "HDFC", "assets.cash", balance="5000"),
        "fund": _account(client, "Index fund", "assets.investment"),
        "groceries": category(client, "Groceries", icon="shopping-cart"),
        "home": category(client, "Household", icon="sofa"),
        "salary": category(client, "Salary", kind="income"),
    }


def _put(client, entry, *parts):
    return client.put(
        f"/api/transactions/{entry}/categories",
        json={"parts": [{"category_id": c, "amount": a} for c, a in parts]},
    )


def test_an_expense_is_split_across_categories_and_the_rest_waits(client, books):
    bank, groceries, home = books["bank"]["id"], books["groceries"]["id"], books["home"]["id"]
    entry = _save(client, "expense", "Big Bazaar", _row(bank, "credit", "1000"), _row(None, "debit", "1000"))
    before = client.get(f"/api/transactions/{entry}/categories").json()
    assert (before["kind"], before["total"], before["left"], before["parts"]) == ("expense", "1000.00", "1000.00", [])
    assert before["editable"]

    split = _put(client, entry, (groceries, "600"), (home, "100"))
    assert split.status_code == 200, split.text
    body = split.json()
    assert [(p["name"], p["amount"]) for p in body["parts"]] == [("Groceries", "600.00"), ("Household", "100.00")]
    assert (body["split"], body["left"]) == ("700.00", "300.00")
    assert balanced(client)
    lines = client.get(f"/api/transactions/{entry}").json()["postings"]
    debits = sorted((p["category_id"] is None, p["amount"]) for p in lines if p["side"] == "debit")
    assert len(debits) == 3, lines
    assert client.get("/api/views/envelopes").json()["to_categorise"]["count"] == 1

    whole = _put(client, entry, (groceries, "1000")).json()
    assert (whole["left"], len(whole["parts"])) == ("0.00", 1)
    assert client.get("/api/views/envelopes").json()["to_categorise"]["count"] == 0

    back = _put(client, entry).json()
    assert (back["left"], back["parts"]) == ("1000.00", [])
    assert client.get(f"/api/accounts/{bank}").json()["balance"] == "4000.00"
    assert balanced(client)


def test_a_split_is_refused_when_it_does_not_fit(client, books):
    bank, groceries, salary = books["bank"]["id"], books["groceries"]["id"], books["salary"]["id"]
    entry = _save(client, "expense", "Shop", _row(bank, "credit", "100"), _row(None, "debit", "100"))
    too_much = _put(client, entry, (groceries, "150"))
    assert too_much.status_code == 400 and "hold" in too_much.json()["detail"]
    wrong = _put(client, entry, (salary, "50"))
    assert wrong.status_code == 400 and "income category" in wrong.json()["detail"]
    twice = _put(client, entry, (groceries, "50"), (groceries, "20"))
    assert twice.status_code == 400
    places = _put(client, entry, (groceries, "10.123"))
    assert places.status_code == 400
    root = client.get("/api/categories/").json()
    waiting = next(c["id"] for c in root if c["name"] == "Uncategorised" and c["kind"] == "expense")
    assert _put(client, entry, (waiting, "10")).status_code == 404
    assert client.get("/api/transactions/00000000-0000-0000-0000-000000000000/categories").status_code == 404


def test_a_transfer_takes_no_category(client, books):
    bank, fund = books["bank"]["id"], books["fund"]["id"]
    sip = _save(client, "transfer", "SIP", _row(bank, "credit", "500"), _row(fund, "debit", "500"))
    read = client.get(f"/api/transactions/{sip}/categories").json()
    assert (read["kind"], read["editable"]) == ("none", False)
    refused = _put(client, sip, (books["groceries"]["id"], "100"))
    assert refused.status_code == 400 and "transfer" in refused.json()["detail"]


def test_income_splits_across_income_categories(client, books):
    bank, salary = books["bank"]["id"], books["salary"]["id"]
    pay = _save(client, "income", "Acme", _row(None, "credit", "900"), _row(bank, "debit", "900"))
    body = _put(client, pay, (salary, "900")).json()
    assert (body["kind"], body["left"], body["parts"][0]["name"]) == ("income", "0.00", "Salary")
    assert balanced(client)


def test_the_entry_page_and_to_sort_show_both_parts(client, books):
    bank, groceries = books["bank"]["id"], books["groceries"]["id"]
    food = client.post("/api/envelopes/", json={"name": "Food", "icon": "utensils"}).json()["id"]
    client.post("/api/envelopes/moves", json={"to_envelope_id": food, "amount": "800", "date": "2026-01-01"})
    entry = _save(client, "expense", "Big Bazaar", _row(bank, "credit", "1000"), _row(None, "debit", "1000"))

    page = client.get(f"/api/views/transactions/{entry}").json()
    assert (page["categories"]["kind"], page["categories"]["left"]) == ("expense", "1000.00")
    assert (page["envelopes"]["direction"], page["envelopes"]["left"]) == ("out", "1000.00")
    assert client.get("/api/views/envelopes").json()["to_sort"] == 1

    listed = client.get("/api/views/to-sort").json()
    assert (listed["count"], listed["uncategorised"], listed["envelope_total"]) == (1, 1, "1000.00")
    [row] = listed["entries"]
    assert (row["row"]["id"], row["kind"], row["category_left"], row["envelope_left"]) == (
        entry,
        "expense",
        "1000.00",
        "1000.00",
    )

    _put(client, entry, (groceries, "1000"))
    client.put(f"/api/envelopes/entries/{entry}", json={"parts": [{"envelope_id": food, "amount": "1000"}]})
    assert client.get("/api/views/to-sort").json()["entries"] == []
    assert client.get("/api/views/envelopes").json()["to_sort"] == 0
