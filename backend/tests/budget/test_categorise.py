"""An entry may be saved with no category (2026-12-13): it waits as Uncategorised on To sort and is filed
later from its own page (services/ledger/categorise.py, `PUT /api/transactions/{transaction_id}/categories`)."""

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


def _balanced(client):
    assert balanced(client)


@pytest.fixture
def books(client):
    return {
        "bank": _account(client, "HDFC", "assets.cash", balance="1000"),
        "home": _account(client, "Home loan", "liabilities.loan"),
        "food": category(client, "Food", icon="utensils"),
        "fuel": category(client, "Fuel"),
        "salary": category(client, "Salary", kind="income"),
    }


def _to_sort(client):
    """The entries on the To sort list with a part on no category."""
    entries = client.get("/api/views/to-sort").json()["entries"]
    return [e for e in entries if e["category_left"] != "0.00"]


def _file(client, transaction_id, category_id, amount):
    parts = [{"category_id": category_id, "amount": amount}]
    return client.put(f"/api/transactions/{transaction_id}/categories", json={"parts": parts})


def test_an_expense_with_no_category_waits_and_is_filed_later(client, books):
    bank, food = books["bank"]["id"], books["food"]["id"]
    _save(client, "expense", "Swiggy", _row(bank, "credit", "40"), _row(food, "debit", "40"))
    waiting = _save(client, "expense", "Swiggy", _row(bank, "credit", "30"), _row(None, "debit", "30"))
    _balanced(client)

    card = client.get("/api/views/envelopes").json()["to_categorise"]
    assert card == {"count": 1, "spent": "30.00", "earned": "0.00"}
    assert [(e["row"]["id"], e["kind"], e["category_left"]) for e in _to_sort(client)] == [
        (waiting, "expense", "30.00")
    ]

    filed = _file(client, waiting, food, "30")
    assert filed.status_code == 200, filed.text
    lines = client.get(f"/api/transactions/{waiting}").json()["postings"]
    assert [p["category_id"] for p in lines if p["side"] == "debit"] == [food]
    assert _to_sort(client) == []
    assert client.get("/api/views/envelopes").json()["to_categorise"]["count"] == 0
    _balanced(client)


def test_income_with_no_category_waits_for_an_earning_one(client, books):
    waiting = _save(client, "income", "Acme", _row(None, "credit", "500"), _row(books["bank"]["id"], "debit", "500"))
    card = client.get("/api/views/envelopes").json()["to_categorise"]
    assert card == {"count": 1, "spent": "0.00", "earned": "500.00"}
    entry = _to_sort(client)[0]
    assert (entry["row"]["id"], entry["kind"], entry["category_left"]) == (waiting, "income", "500.00")
    wrong = _file(client, waiting, books["food"]["id"], "500")
    assert wrong.status_code == 400 and "income" in wrong.text
    right = _file(client, waiting, books["salary"]["id"], "500")
    assert right.status_code == 200, right.text


def test_filing_is_refused_for_built_in_closed_and_unknown(client, books):
    waiting = _save(client, "expense", "Shop", _row(books["bank"]["id"], "credit", "5"), _row(None, "debit", "5"))
    built_in = next(c for c in client.get("/api/categories/").json() if c["system_key"] == "uncategorised.expense")
    assert _file(client, waiting, built_in["id"], "5").status_code in (400, 404)
    client.post(f"/api/categories/{books['fuel']['id']}/close")
    closed = _file(client, waiting, books["fuel"]["id"], "5")
    assert closed.status_code == 400 and "closed" in closed.text
    assert _file(client, "00000000-0000-0000-0000-000000000001", books["food"]["id"], "5").status_code == 404
    assert len(_to_sort(client)) == 1, "nothing refused was saved"


def test_interest_on_a_loan_waits_to_be_categorised_like_any_expense(client, books):
    """A category is just where the money went (2026-12-19): loan interest left on the root waits, as any expense."""
    _save(client, "expense", "Bank", _row(books["home"]["id"], "credit", "750"), _row(None, "debit", "750"))
    assert client.get("/api/views/envelopes").json()["to_categorise"]["count"] == 1
